"""mem0 (mem0ai) peer — optional pip install mem0ai; requires OPENAI_API_KEY for embeddings."""

from __future__ import annotations

import os
from typing import Any

from benchmarks.bench_harness import session_markdown_body
from benchmarks.keys import CONTENT, MEMORY_FIELD, PEER_MEM0, ROLE, ROLE_USER, TEXT
from benchmarks.peers.base import PeerCapabilities, PeerHealth, PeerQuery, PeerQueryResult

MIN_ROUNDTRIP_REPLY_CHARS = 10
MIN_SEARCH_LIMIT = 20
BODY_MATCH_CHARS = 200
ROUNDTRIP_QUERY_CHARS = 120
ROUNDTRIP_MATCH_CHARS = 80


class Mem0PeerAdapter:
    peer_id = PEER_MEM0

    def __init__(self, *, cache_root: Any) -> None:
        self._cache_root = cache_root
        self._memory = None

    def _get_memory(self) -> Any:
        if self._memory is None:
            from mem0 import Memory

            self._memory = Memory()
        return self._memory

    def health(self) -> PeerHealth:
        try:
            import mem0  # noqa: F401 - availability probe
        except ImportError:
            return PeerHealth(
                ok=False,
                reason="mem0ai not installed",
                detail="pip install mem0ai (see requirements-optional.txt)",
            )
        if not os.environ.get("OPENAI_API_KEY") and not os.environ.get("MEM0_API_KEY"):
            return PeerHealth(
                ok=False,
                reason="missing OPENAI_API_KEY",
                detail="mem0 OSS embeddings typically need OPENAI_API_KEY in the environment",
            )
        return PeerHealth(ok=True)

    def capabilities(self) -> PeerCapabilities:
        return PeerCapabilities(
            heavy_deps=True,
            peer_id=self.peer_id,
            display_name=PEER_MEM0,
            python_sdk=True,
            http_api=True,
            cli=True,
            mcp=False,
            requires_network=True,
            license_hint="apache-2.0",
            verbatim_ingest=True,
        )

    def ingest_and_query(self, **query: Any) -> PeerQueryResult:
        haystack = PeerQuery(**query)
        memory = self._get_memory()
        bench_uid = f"lme_q_{haystack.run_idx:05d}"
        bodies = _ingest(memory, haystack, bench_uid)
        results = memory.search(
            haystack.question, user_id=bench_uid, limit=max(haystack.n_fetch, MIN_SEARCH_LIMIT)
        )
        rows = _extract_rows(results)
        ranked = _rank_by_match(rows, bodies) or _rank_by_mention(rows, haystack.session_ids)
        roundtrip_ok = None
        if haystack.session_ids and bodies:
            roundtrip_ok = _roundtrip(memory, bodies[haystack.session_ids[0]], bench_uid)
        return PeerQueryResult(ranked_session_ids=ranked, roundtrip_ok=roundtrip_ok)


def _ingest(memory: Any, haystack: PeerQuery, bench_uid: str) -> dict[str, str]:
    """Add every session verbatim; returns session id -> markdown body."""
    bodies: dict[str, str] = {}
    for sid, sess, date in zip(
        haystack.session_ids, haystack.sessions, haystack.dates, strict=False
    ):
        body = session_markdown_body(sess, include_assistant=True)
        bodies[sid] = body
        memory.add(
            [{ROLE: ROLE_USER, CONTENT: body}],
            user_id=bench_uid,
            metadata={"session_id": sid, "bench_date": date},
            infer=False,
        )
    return bodies


def _extract_rows(r: Any) -> list[dict[str, Any]]:
    if isinstance(r, list):
        return [x for x in r if isinstance(x, dict)]
    if isinstance(r, dict):
        for k in ("results", "memories", "data"):
            v = r.get(k)
            if isinstance(v, list):
                return [x for x in v if isinstance(x, dict)]
    return []


def _row_session_id(row: dict[str, Any], bodies: dict[str, str]) -> object:
    """The session a result came from, by metadata or else by matching its text."""
    sid = None
    meta = row.get("metadata") or row.get("meta") or {}
    if isinstance(meta, dict):
        sid = meta.get("session_id")
    if not sid and isinstance(row.get(MEMORY_FIELD), str):
        t = row[MEMORY_FIELD]
        for s, b in bodies.items():
            if t.strip()[:BODY_MATCH_CHARS] in b or b[:BODY_MATCH_CHARS] in t:
                return s
    return sid


def _rank_by_match(rows: list[dict[str, Any]], bodies: dict[str, str]) -> list[str]:
    ids = (_row_session_id(row, bodies) for row in rows)
    return list(dict.fromkeys(sid for sid in ids if isinstance(sid, str)))


def _rank_by_mention(rows: list[dict[str, Any]], session_ids: list[str]) -> list[str]:
    """Fallback: rank session ids by their appearance in the result text."""
    ranked: dict[str, None] = {}
    for row in rows:
        txt = str(row.get(MEMORY_FIELD) or row.get(TEXT) or "")
        ranked.update(dict.fromkeys(sid for sid in session_ids if sid in txt))
    return list(ranked)


def _roundtrip(memory: Any, body: str, bench_uid: str) -> bool | None:
    """Whether searching for a session's own opening returns that session's text."""
    try:
        reply = memory.search(body[:ROUNDTRIP_QUERY_CHARS], user_id=bench_uid, limit=3)
        rows = _extract_rows(reply)
        if not rows:
            return None
        found = str(rows[0].get(MEMORY_FIELD) or "")
        return len(found) > MIN_ROUNDTRIP_REPLY_CHARS and (
            body[:ROUNDTRIP_MATCH_CHARS] in found or found[:ROUNDTRIP_MATCH_CHARS] in body
        )
    except Exception:
        return None

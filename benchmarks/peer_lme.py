"""LongMemEval-style runs against optional peer memory backends (mem0, shell bridges, …)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lib.config_loader import deep_merge

from benchmarks.bench_harness import RetrievalScorer, config_hash
from benchmarks.keys import (
    BACKEND,
    CONFIG_HASH,
    ELAPSED_S,
    ERROR,
    FAILURES,
    HAYSTACK_SESSIONS,
    PEER,
    PEERS,
    QUESTION,
    QUESTION_ID,
    RAW_COMPRESSOR,
    SUITE,
    SUMMARY,
)
from benchmarks.lme_bench import _load_lme_data
from benchmarks.peer_report import finalize_peer_lme_run
from benchmarks.peers import (
    dimensions_to_jsonable,
    get_peer_adapter,
    merge_dimension_scores,
)
from benchmarks.peers.registry import default_peer_cache_root

__all__ = ["finalize_peer_lme_run", "run_lme_peers"]

MIN_FETCH = 20
FETCH_PER_TOP_K = 4
REPORTED_SESSIONS = 10


def _avg(xs: list[float]) -> float:
    return round(sum(xs) / max(len(xs), 1), 4)


@dataclass
class _PeerOptions:
    peer_ids: list[str]
    limit: int = 0
    top_k: int = 5
    strict_peers: bool = False


@dataclass
class _PeerScores:
    """Scores and misses accumulated while one peer answers the questions."""

    scorer: RetrievalScorer = field(default_factory=RetrievalScorer)
    failures: list[dict[str, Any]] = field(default_factory=list)
    roundtrip_last: bool | None = None


def _ask_peer(
    adapter: Any,
    cache_dir: Path,
    numbered: tuple[int, dict[str, Any]],
    top_k: int,
    scores: _PeerScores,
) -> None:
    idx, entry = numbered
    sessions = entry[HAYSTACK_SESSIONS]
    session_ids = entry["haystack_session_ids"]
    dates = entry["haystack_dates"]
    question = entry[QUESTION]
    gold = set(entry["answer_session_ids"])
    qid = entry.get(QUESTION_ID, str(idx))
    corpus_sids = list(session_ids)

    run_cache = cache_dir / f"q_{idx:05d}"
    run_cache.mkdir(parents=True, exist_ok=True)

    query_result = adapter.ingest_and_query(
        sessions=sessions,
        session_ids=session_ids,
        dates=dates,
        question=question,
        n_fetch=max(top_k * FETCH_PER_TOP_K, MIN_FETCH, len(corpus_sids)),
        run_idx=idx,
        run_cache=run_cache,
    )

    ordered_sids = query_result.ranked_session_ids
    scores.roundtrip_last = query_result.roundtrip_ok

    _, _, hit = scores.scorer.score(ordered_sids, corpus_sids, set(gold))
    if not hit:
        scores.failures.append(
            {
                QUESTION_ID: qid,
                QUESTION: question,
                "gold_sessions": list(gold),
                "ordered_sessions": ordered_sids[:REPORTED_SESSIONS],
            }
        )


def _dimensions(peer_id: str, cap: Any, roundtrip_ok: bool | None) -> Any:
    return merge_dimension_scores(
        peer_id, cap, heavy_deps=cap.heavy_deps, roundtrip_ok=roundtrip_ok
    )


def _skipped(health: dict[str, Any], dimensions: Any, error: str | None = None) -> dict[str, Any]:
    return {
        "skipped": True,
        **({} if error is None else {ERROR: error}),
        "health": health,
        "dimensions": dimensions_to_jsonable(dimensions),
        SUMMARY: None,
    }


class _PeerBench:
    """One LME question set run against several peers."""

    def __init__(self, data: list[dict], vault: Path, cfg: dict, opts: _PeerOptions) -> None:
        self.data = data
        self.vault = vault
        self.cfg = cfg
        self.opts = opts

    def run(self, peer_id: str) -> tuple[dict[str, Any], Any]:
        """The peer's report entry, plus its dimension scores when it ran to the end."""
        adapter = get_peer_adapter(peer_id, cfg=self.cfg)
        health = adapter.health()
        cap = adapter.capabilities()

        if not health.ok:
            skipped = _skipped(
                {"ok": False, "reason": health.reason, "detail": health.detail},
                _dimensions(peer_id, cap, None),
            )
            if self.opts.strict_peers:
                raise RuntimeError(f"peer {peer_id} unavailable (strict): {health.reason}")
            return skipped, None

        scores = _PeerScores()
        t0 = time.monotonic()
        try:
            for idx, entry in enumerate(self.data):
                cache_dir = default_peer_cache_root(self.cfg) / peer_id
                _ask_peer(adapter, cache_dir, (idx, entry), self.opts.top_k, scores)
        except Exception as e:
            skipped = _skipped(
                {"ok": False, "reason": "runtime_error", "detail": str(e)},
                _dimensions(peer_id, cap, scores.roundtrip_last),
                str(e),
            )
            if self.opts.strict_peers:
                raise
            return skipped, None
        return self._finish(peer_id, cap, scores, time.monotonic() - t0)

    def _finish(
        self, peer_id: str, cap: Any, scores: _PeerScores, elapsed: float
    ) -> tuple[dict[str, Any], Any]:
        dimensions = _dimensions(peer_id, cap, scores.roundtrip_last)
        summary = {
            SUITE: "lme_peer",
            PEER: peer_id,
            BACKEND: f"peer:{peer_id}",
            "compressor": RAW_COMPRESSOR,
            "questions": len(self.data),
            ELAPSED_S: round(elapsed, 2),
            CONFIG_HASH: config_hash(self.cfg),
            **scores.scorer.summary(),
            FAILURES: len(scores.failures),
        }
        entry = {
            "skipped": False,
            "health": {"ok": True, "reason": "", "detail": ""},
            "dimensions": dimensions_to_jsonable(dimensions),
            SUMMARY: summary,
            FAILURES: scores.failures,
        }
        return entry, dimensions


def run_lme_peers(
    data_path: Path | list[dict],
    vault: Path,
    cfg: dict,
    **options: Any,
) -> dict[str, Any]:
    """
    Run LME against each peer id. Skipped peers still emit dimensions (proxy).

    Options: ``peer_ids`` (required), ``limit``, ``top_k``, ``strict_peers``.

    Returns ``{"suite": "lme_peers", "peers": { peer_id: {...} }}``.
    """
    opts = _PeerOptions(**options)
    data = _load_lme_data(data_path)
    if opts.limit > 0:
        data = data[: opts.limit]

    cfg_run = deep_merge(cfg, {})
    out: dict[str, Any] = {
        SUITE: "lme_peers",
        "questions": len(data),
        CONFIG_HASH: config_hash(cfg_run),
        PEERS: {},
    }

    bench = _PeerBench(data, vault, cfg_run, opts)
    for raw_pid in opts.peer_ids:
        peer_id = str(raw_pid).strip().lower().replace("_", "-")
        result, dimensions = bench.run(peer_id)
        out[PEERS][peer_id] = result
        if dimensions is not None:
            finalize_peer_lme_run(
                vault,
                cfg_run,
                peer_id=peer_id,
                summary=result[SUMMARY],
                dimensions=dimensions,
                failures=result[FAILURES],
                limit=opts.limit,
            )
    return out

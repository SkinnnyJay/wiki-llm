"""LoCoMo benchmark — snap-research/locomo locomo10.json → LME-style retrieval eval."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from benchmarks.keys import (
    BACKEND,
    BENCHMARK,
    COMPRESS_METHOD,
    CONTENT,
    DATA_CACHE_DIR,
    DEFAULT_DATA_CACHE_DIR,
    ENCODING,
    FTS5_BACKEND,
    HAYSTACK_SESSIONS,
    MESSAGE,
    QUESTION,
    QUESTION_ID,
    RAW_COMPRESSOR,
    ROLE,
    ROLE_ASSISTANT,
    ROLE_USER,
    SEARCH,
    STATUS,
    STATUS_ERROR,
    SUITE,
    SUITE_LOCOMO,
    SUMMARY,
    TEXT,
)

MIN_CACHED_DATASET_BYTES = 1000
DOWNLOAD_TIMEOUT_SECONDS = 600

_LOCOMO_URL = "https://raw.githubusercontent.com/snap-research/locomo/main/data/locomo10.json"


def download_locomo(cache_dir: Path) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    dest = cache_dir / "locomo10.json"
    if dest.is_file() and dest.stat().st_size > MIN_CACHED_DATASET_BYTES:
        return dest
    print(f"Downloading LoCoMo dataset to {dest} ...")
    req = urllib.request.Request(_LOCOMO_URL, method="GET")
    with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT_SECONDS) as resp:
        dest.write_bytes(resp.read())
    return dest


def _session_numbers(conv: dict[str, Any]) -> list[int]:
    nums: set[int] = set()
    for k in conv:
        m = re.match(r"session_(\d+)$", k)
        if m:
            nums.add(int(m.group(1)))
    return sorted(nums)


def _turns_to_lme_session(
    turns: list[dict[str, Any]],
    *,
    speaker_a: str,
    speaker_b: str,
) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for t in turns:
        if not isinstance(t, dict) or TEXT not in t:
            continue
        sp = str(t.get("speaker", ""))
        role = ROLE_USER if sp == speaker_a else ROLE_ASSISTANT
        out.append({ROLE: role, CONTENT: str(t.get(TEXT, ""))})
    return out


def _evidence_to_gold_sids(evidence: list[Any]) -> set[str]:
    """Map LoCoMo evidence ids like D18:5 → session id S18."""
    gold: set[str] = set()
    for ev in evidence:
        if not isinstance(ev, str) or not ev.startswith("D"):
            continue
        head = ev.split(":", 1)[0]
        num = head[1:] if len(head) > 1 else ""
        if num.isdigit():
            gold.add(f"S{num}")
    return gold


def locomo_to_lme_entries(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert LoCoMo JSON array to LME-shaped entries for ``run_lme``."""
    entries: list[dict[str, Any]] = []
    for ci, item in enumerate(raw):
        conv = item.get("conversation") or {}
        speaker_a = str(conv.get("speaker_a", "SpeakerA"))
        speaker_b = str(conv.get("speaker_b", "SpeakerB"))
        nums = _session_numbers(conv)
        sessions: list[list[dict[str, str]]] = []
        session_ids: list[str] = []
        dates: list[str] = []
        for n in nums:
            key = f"session_{n}"
            turns = conv.get(key)
            if not isinstance(turns, list):
                continue
            sessions.append(_turns_to_lme_session(turns, speaker_a=speaker_a, speaker_b=speaker_b))
            session_ids.append(f"S{n}")
            dt = conv.get(f"session_{n}_date_time", "")
            dates.append(str(dt) if dt is not None else "")

        if not sessions:
            continue

        for qi, qa in enumerate(item.get("qa") or []):
            if not isinstance(qa, dict):
                continue
            q = qa.get(QUESTION)
            if not q:
                continue
            ev = qa.get("evidence") or []
            gold = _evidence_to_gold_sids(ev if isinstance(ev, list) else [])
            if not gold:
                continue
            qid = f"locomo_c{ci}_q{qi}"
            entries.append(
                {
                    HAYSTACK_SESSIONS: sessions,
                    "haystack_session_ids": session_ids,
                    "haystack_dates": dates,
                    QUESTION: str(q),
                    "answer_session_ids": list(gold),
                    QUESTION_ID: qid,
                }
            )
    return entries


def run_locomo(
    vault: Path,
    cfg: dict[str, Any],
    *,
    limit: int = 0,
    data_path: Path | None = None,
) -> dict[str, Any]:
    from benchmarks.lme_bench import complete_lme_derived_suite, run_lme

    cache = Path(
        os.path.expanduser((cfg.get(BENCHMARK) or {}).get(DATA_CACHE_DIR, DEFAULT_DATA_CACHE_DIR))
    )
    path = data_path if data_path and data_path.is_file() else download_locomo(cache)
    with path.open(encoding=ENCODING) as f:
        raw = json.load(f)
    if not isinstance(raw, list):
        return {
            SUMMARY: {
                SUITE: SUITE_LOCOMO,
                STATUS: STATUS_ERROR,
                MESSAGE: "Expected JSON array",
            },
        }

    entries = locomo_to_lme_entries(raw)
    if limit > 0:
        entries = entries[:limit]

    bcfg = cfg.get(BENCHMARK) or {}
    backend = (bcfg.get(SEARCH) or {}).get(BACKEND, FTS5_BACKEND)
    comp = bcfg.get(COMPRESS_METHOD, RAW_COMPRESSOR)

    result = run_lme(
        entries,
        vault,
        cfg,
        backend=backend,
        compressor_name=comp,
        limit=0,
        top_k=10,
    )
    return complete_lme_derived_suite(
        vault,
        cfg,
        result,
        suite=SUITE_LOCOMO,
        backend=backend,
        compressor=comp,
        entry_count=len(entries),
    )

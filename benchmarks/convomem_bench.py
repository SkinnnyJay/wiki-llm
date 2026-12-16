"""ConvoMem-style benchmark — accepts LME-shaped JSON for retrieval scoring."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from benchmarks.keys import (
    BACKEND,
    BENCHMARK,
    COMPRESS_METHOD,
    ENCODING,
    FTS5_BACKEND,
    HAYSTACK_SESSIONS,
    MESSAGE,
    RAW_COMPRESSOR,
    SEARCH,
    STATUS,
    STATUS_ERROR,
    SUITE,
    SUITE_CONVOMEM,
    SUMMARY,
)


def _unscored(status: str, message: str) -> dict[str, Any]:
    return {SUMMARY: {SUITE: SUITE_CONVOMEM, STATUS: status, MESSAGE: message}}


def _pending() -> dict[str, Any]:
    return {
        SUMMARY: {
            SUITE: SUITE_CONVOMEM,
            STATUS: "pending",
            "questions": 0,
            MESSAGE: (
                "Pass --data /path/to/lme-shaped.json (array of haystack+question rows). "
                "See benchmarks/README.md for ConvoMem dataset pointers."
            ),
        },
    }


def _shape_error(raw: Any) -> str | None:
    if not isinstance(raw, list) or not raw:
        return "Expected a non-empty JSON array"
    first = raw[0]
    if not isinstance(first, dict) or HAYSTACK_SESSIONS not in first:
        return (
            "Each item must include haystack_sessions, haystack_session_ids, "
            "haystack_dates, question, answer_session_ids"
        )
    return None


def run_convomem(
    vault: Path,
    cfg: dict[str, Any],
    *,
    limit: int = 0,
    data_path: Path | None = None,
) -> dict[str, Any]:
    """
    Run retrieval when ``data_path`` points to a JSON array of LME-shaped entries
    (``haystack_sessions``, ``haystack_session_ids``, ``haystack_dates``,
    ``question``, ``answer_session_ids``).

    Full Salesforce/ConvoMem HF layouts are not auto-downloaded (multi-GB);
    convert or subset to this shape offline. See benchmarks/README.md.
    """
    from benchmarks.lme_bench import complete_lme_derived_suite, run_lme

    if data_path is None or not data_path.is_file():
        return _pending()

    try:
        with data_path.open(encoding=ENCODING) as f:
            raw = json.load(f)
    except Exception as e:
        return _unscored(STATUS_ERROR, str(e))

    problem = _shape_error(raw)
    if problem:
        return _unscored(STATUS_ERROR, problem)

    entries = raw[:limit] if limit > 0 else raw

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
        top_k=5,
    )
    return complete_lme_derived_suite(
        vault,
        cfg,
        result,
        suite=SUITE_CONVOMEM,
        backend=backend,
        compressor=comp,
        entry_count=len(entries),
    )

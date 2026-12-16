"""Classify and report LME retrieval misses."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from benchmarks.keys import (
    ENCODING,
    ENCODING_ERRORS,
    FAILURE_BUCKET_COUNTS,
    FAILURE_COUNT,
    QUESTION,
    QUESTION_ID,
)


def _gold_sid_in_paths(paths: list[str], gold: set[str], path_to_sid: dict[str, str]) -> bool:
    for p in paths:
        sid = path_to_sid.get(p.replace("\\", "/"))
        if sid and sid in gold:
            return True
    return False


@dataclass
class _LlmState:
    want_llm: bool
    can_run: bool
    env_on: bool


def _classify_lme_failure(gold: set[str], gold_in_pool: bool, hit: bool, **llm: bool) -> str:
    """P pool miss, R rank miss, M multi-gold, L LLM/env cannot run.

    Requires the keywords ``want_llm``, ``can_run`` and ``env_on``.
    """
    state = _LlmState(**llm)
    if hit:
        return ""
    if state.want_llm and not state.can_run and state.env_on:
        return "L"
    if not gold_in_pool:
        return "P"
    if len(gold) > 1:
        return "M"
    return "R"


def analyze_lme_failures_log(path: Path) -> dict[str, Any]:
    """
    Parse ``lme_failures.jsonl`` (one JSON object per line) into a summary dict.
    Used by ``llm-wiki benchmark analyze lme``.
    """
    rows: list[dict[str, Any]] = []
    if path.is_file():
        with path.open(encoding=ENCODING, errors=ENCODING_ERRORS) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    buckets = Counter(str(r.get("failure_bucket") or "?") for r in rows)
    llm_yes = sum(1 for r in rows if r.get("llm_invoked"))
    pool_yes = sum(1 for r in rows if r.get("gold_in_pool_pre_llm"))
    adaptive_skipped = sum(1 for r in rows if r.get("llm_adaptive_skip"))
    reordered = sum(1 for r in rows if r.get("llm_rerank_reordered") is True)
    return {
        "path": str(path.resolve()),
        "exists": path.is_file(),
        FAILURE_COUNT: len(rows),
        FAILURE_BUCKET_COUNTS: dict(sorted(buckets.items())),
        "llm_invoked_count": llm_yes,
        "gold_in_pool_pre_llm_count": pool_yes,
        "llm_adaptive_skip_count": adaptive_skipped,
        "llm_rerank_reordered_count": reordered,
        "question_ids": [r.get(QUESTION_ID) for r in rows],
        "rows": rows,
    }


def format_lme_failures_analysis(summary: dict[str, Any], *, max_question_chars: int = 72) -> str:
    """Plain-text report for terminal use."""
    lines: list[str] = []
    lines.append(f"path: {summary.get('path')}")
    lines.append(f"failures: {summary.get(FAILURE_COUNT)}  (file exists: {summary.get('exists')})")
    bc = summary.get(FAILURE_BUCKET_COUNTS) or {}
    if bc:
        lines.append("buckets: " + ", ".join(f"{k}={v}" for k, v in sorted(bc.items())))
    lines.append(
        "gold_in_pool_pre_llm: "
        f"{summary.get('gold_in_pool_pre_llm_count')}/{summary.get(FAILURE_COUNT)}"
    )
    lines.append(f"llm_invoked: {summary.get('llm_invoked_count')}/{summary.get(FAILURE_COUNT)}")
    lines.append(f"llm_adaptive_skip (on miss rows): {summary.get('llm_adaptive_skip_count')}")
    lines.append(
        f"llm_rerank_reordered (True on miss rows): {summary.get('llm_rerank_reordered_count')}"
    )
    lines.append("")
    for r in summary.get("rows") or []:
        qid = r.get(QUESTION_ID, "")
        b = r.get("failure_bucket", "")
        q = (r.get(QUESTION) or "").replace("\n", " ")
        if len(q) > max_question_chars:
            q = q[: max_question_chars - 3] + "..."
        lines.append(f"  [{b}] {qid}  {q}")
    return "\n".join(lines) + "\n"

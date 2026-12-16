"""Deterministic schedule of rerank_llm trials and how to compare their results."""

from __future__ import annotations

from typing import Any

from benchmarks.keys import FAILURES, MAX_CHARS, MAX_PICKS, RECALL_AT_5

FUSE_WEIGHTS = [0.25, 0.28, 0.30, 0.32, 0.35, 0.38, 0.40, 0.42, 0.45, 0.48]
MAX_PICKS_CHOICES = [5, 6, 7, 8, 9, 10, 11, 12]
MAX_CHARS_CHOICES = [2800, 3200, 3600, 4000, 4400, 4800, 5200]
ADAPTIVE_THRESHOLDS = [0.40, 0.45, 0.50, 0.55, 0.60]
MISSING_FAILURES = 9999


def _trial_schedule(n: int) -> list[dict[str, Any]]:
    """Deterministic n micro-knob combinations (rerank_llm patch only)."""
    out: list[dict[str, Any]] = []
    for i in range(n):
        picks_stride = len(FUSE_WEIGHTS)
        chars_stride = picks_stride * len(MAX_PICKS_CHOICES)
        threshold_stride = chars_stride * len(MAX_CHARS_CHOICES)
        trial: dict[str, Any] = {
            "fuse_original_rrf": True,
            "fuse_original_weight": FUSE_WEIGHTS[i % len(FUSE_WEIGHTS)],
            "fuse_rrf_k": 60,
            MAX_PICKS: MAX_PICKS_CHOICES[(i // picks_stride) % len(MAX_PICKS_CHOICES)],
            MAX_CHARS: MAX_CHARS_CHOICES[(i // chars_stride) % len(MAX_CHARS_CHOICES)],
            "invoke_when": "always",
        }
        if i % 2 != 0:
            trial["invoke_when"] = "adaptive"
            trial["adaptive_confidence_threshold"] = ADAPTIVE_THRESHOLDS[
                (i // threshold_stride) % len(ADAPTIVE_THRESHOLDS)
            ]
        out.append(trial)
    return out


def _is_better(a: dict[str, Any], b: dict[str, Any]) -> bool:
    ra = float(a.get(RECALL_AT_5, 0))
    rb = float(b.get(RECALL_AT_5, 0))
    if ra > rb:
        return True
    if ra < rb:
        return False
    fa = int(a.get(FAILURES, MISSING_FAILURES))
    fb = int(b.get(FAILURES, MISSING_FAILURES))
    return fa < fb

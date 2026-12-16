"""Decide whether first-stage retrieval is weak enough to spend an LLM rerank."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from benchmarks.harness.lexical import MIN_PATHS_TO_RERANK, lexical_overlap_score_path

MIN_CONFIDENCE_DENOMINATOR = 0.01


@dataclass
class _ConfidenceOptions:
    head: int = 5
    lookback: int = 24
    tail_margin: float = 0.12
    min_head_lex: float = 3.5
    max_chars: int = 12000


def compute_rerank_confidence(
    question: str,
    paths: list[str],
    vault: Path,
    **options: Any,
) -> float:
    """
    Cheap heuristic: **higher** confidence means BM25/lexical retrieval is strong
    enough that skipping LLM rerank is reasonable (fewer API calls; intended to
    avoid regressions on easy questions).

    Does **not** use gold labels. Returns a value in ``[0.0, 1.0]``:
    - ``0.0`` — always spend an LLM rerank (weak head, tail competitive with head,
      or too few paths to compare).
    - Otherwise ``min(1.0, (max_h - max_t) / max(max_h, 0.01))`` where ``max_h`` is
      the best lexical score in the top ``head`` paths and ``max_t`` in the
      ``lookback`` window below ``head``.

    Options: ``head`` (5), ``lookback`` (24), ``tail_margin`` (0.12),
    ``min_head_lex`` (3.5), ``max_chars`` (12000).

    Pair with ``adaptive_confidence_threshold``: skip LLM when
    ``confidence >= threshold``.
    """
    opts = _ConfidenceOptions(**options)
    if not paths or len(paths) < MIN_PATHS_TO_RERANK:
        return 0.0

    def best(candidates: list[str]) -> float:
        return max(
            lexical_overlap_score_path(question, vault, p, max_chars=opts.max_chars)
            for p in candidates
        )

    head_n = max(1, min(int(opts.head), len(paths)))
    max_h = best(paths[:head_n])
    end = min(len(paths), head_n + max(0, int(opts.lookback)))
    if end <= head_n:
        return 0.0 if max_h < float(opts.min_head_lex) else 1.0
    max_t = best(paths[head_n:end])
    if max_h < float(opts.min_head_lex):
        return 0.0
    if max_t >= max_h - float(opts.tail_margin):
        return 0.0
    return min(1.0, (max_h - max_t) / max(max_h, MIN_CONFIDENCE_DENOMINATOR))


def adaptive_should_run_llm_rerank(
    question: str,
    paths: list[str],
    vault: Path,
    **options: Any,
) -> bool:
    """
    Cheap heuristic: spend an LLM rerank call when (a) the best lexical match among
    paths ``head..head+lookback`` is competitive with the best among the first
    ``head`` paths (suggests a better session may sit below the RRF top-5), or (b)
    the best lexical score in the top ``head`` is weak (ambiguous / paraphrase-heavy).

    Does **not** use gold labels. When this returns **False**, BM25/RRF + top-5 lexical
    look strong enough that we skip LLM to avoid regressions on easy questions.

    Equivalent to ``compute_rerank_confidence(...) < confidence_threshold`` for
    ``invoke_when: adaptive`` (default threshold ``0.5``). Takes the same options as
    ``compute_rerank_confidence`` plus ``confidence_threshold``.
    """
    threshold = options.pop("confidence_threshold", 0.5)
    return compute_rerank_confidence(question, paths, vault, **options) < float(threshold)

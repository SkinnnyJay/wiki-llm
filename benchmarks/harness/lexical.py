"""Lexical overlap between a question and session documents."""

from __future__ import annotations

from pathlib import Path

from lib.rank_fusion import reciprocal_rank_fusion

from benchmarks.harness.documents import (
    content_words,
    lowered_words,
    read_text_or_empty,
    strip_frontmatter,
)
from benchmarks.harness.fusion import DEFAULT_RRF_K

RERANK_SKIP_MAX_PATHS = 5
MIN_PATHS_TO_RERANK = 2
LEXICAL_MAX_DOC_CHARS = 80000
HEAD_REFINE_MAX_DOC_CHARS = 60000
OVERLAP_WEIGHT = 3.0
SUBSTRING_WEIGHT = 0.15
HEAD_OVERLAP_WEIGHT = 2.0
HEAD_SUBSTRING_WEIGHT = 0.05


def _match_counts(q_words: set[str], vault: Path, rel: str, max_chars: int) -> tuple[int, int]:
    """Question words matched as whole words and as substrings in one document."""
    low = strip_frontmatter(read_text_or_empty(vault / rel)[:max_chars]).lower()
    overlap = len(q_words & set(content_words(low)))
    return overlap, sum(1 for w in q_words if w in low)


def _score(q_words: set[str], vault: Path, rel: str, max_chars: int) -> float:
    overlap, substr_hits = _match_counts(q_words, vault, rel, max_chars)
    return float(overlap) * OVERLAP_WEIGHT + float(substr_hits) * SUBSTRING_WEIGHT


def _by_score(scored: list[tuple[float, int, str]]) -> list[str]:
    """Best score first; ties keep the original order."""
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [x[2] for x in scored]


def refine_head_lexical_overlap(
    question: str,
    paths: list[str],
    vault: Path,
    *,
    head: int = 40,
) -> list[str]:
    """
    Re-score only the first `head` paths by question↔document word overlap (ties
    preserve original order). Keeps BM25/RRF tail intact.
    """
    if len(paths) <= RERANK_SKIP_MAX_PATHS:
        return paths
    q_words = set(lowered_words(question))
    if not q_words:
        return paths
    head = min(head, len(paths))
    scored: list[tuple[float, int, str]] = []
    for orig_i, rel in enumerate(paths[:head]):
        overlap, substr = _match_counts(q_words, vault, rel, HEAD_REFINE_MAX_DOC_CHARS)
        score = float(overlap) * HEAD_OVERLAP_WEIGHT + float(substr) * HEAD_SUBSTRING_WEIGHT
        scored.append((score, orig_i, rel))
    return _by_score(scored) + paths[head:]


def lexical_overlap_score_path(
    question: str,
    vault: Path,
    rel: str,
    *,
    max_chars: int = LEXICAL_MAX_DOC_CHARS,
) -> float:
    """
    Single-path lexical score (same formula as ``rerank_paths_lexical``) for
    adaptive / diagnostic use without reordering the full list.
    """
    q_words = set(lowered_words(question))
    if not q_words:
        return 0.0
    return _score(q_words, vault, rel, max_chars)


def rerank_paths_lexical(
    question: str,
    paths: list[str],
    vault: Path,
    *,
    max_paths: int = 200,
    max_chars: int = LEXICAL_MAX_DOC_CHARS,
) -> list[str]:
    """
    Re-order retrieval paths by lexical overlap between the question and each
    document body. Helps when BM25 ranks the gold session below the headline top-K
    but still within a larger candidate pool.
    """
    if not paths:
        return paths
    q_words = set(lowered_words(question))
    if not q_words:
        return paths
    head = _by_score(
        [
            (_score(q_words, vault, rel, max_chars), orig_i, rel)
            for orig_i, rel in enumerate(paths[:max_paths])
        ]
    )
    seen = set(head)
    return head + [p for p in paths if p not in seen]


def fuse_paths_rrf_lexical(
    question: str,
    paths: list[str],
    vault: Path,
    *,
    rrf_k: int = DEFAULT_RRF_K,
) -> list[str]:
    """
    Combine BM25 order with lexical overlap order via reciprocal rank fusion.
    Pure lexical re-ordering can hurt recall; blending preserves strong BM25 hits
    while surfacing sessions that match many question terms.
    """
    if len(paths) < MIN_PATHS_TO_RERANK:
        return paths
    lex_order = rerank_paths_lexical(question, list(paths), vault, max_paths=len(paths))
    return reciprocal_rank_fusion([paths, lex_order], k=rrf_k)

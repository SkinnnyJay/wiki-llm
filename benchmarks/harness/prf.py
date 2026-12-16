"""Pseudo-relevance feedback retrieval over one question's haystack."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.rank_fusion import reciprocal_rank_fusion

from benchmarks.harness.documents import (
    lowered_words,
    read_text_or_empty,
    strip_frontmatter,
)
from benchmarks.harness.fusion import DEFAULT_RRF_K, reciprocal_rank_fusion_weighted
from benchmarks.harness.search import and_query_paths
from benchmarks.harness.stopwords import _PRF_SKIP
from benchmarks.harness.tfidf import tfidf_corpus_rank_from_tokens, tfidf_corpus_rank_paths

MAX_OR_BOOST = 4
PRF_MAX_DOC_CHARS = 40000
PRF_EXPANSION_TERMS = 16


@dataclass
class _PrfOptions:
    limit: int
    rrf_k: int = DEFAULT_RRF_K
    path_to_sid: dict[str, str] | None = None
    tfidf_rrf: bool = True
    docs_tokens: dict[str, list[str]] | None = None
    rrf_boost_or: int = 2
    tfidf_rrf_weight: float = 1.0


@dataclass
class _PrfAndOptions(_PrfOptions):
    and_rrf: bool = True


def _expansion_words(vault: Path, rel: str, opts: _PrfOptions) -> list[str]:
    if opts.docs_tokens is not None and rel in opts.docs_tokens:
        return [w for w in opts.docs_tokens[rel] if w not in _PRF_SKIP]
    raw = strip_frontmatter(read_text_or_empty(vault / rel)[:PRF_MAX_DOC_CHARS])
    return [w for w in lowered_words(raw) if w not in _PRF_SKIP]


def _feedback_paths(vault: Path, fts: Any, question: str, opts: _PrfOptions) -> list[str]:
    """Results for the question expanded with frequent words of the top hit."""
    top = fts.search(question, limit=1)
    if not top:
        return []
    freq = Counter(_expansion_words(vault, top[0].path, opts))
    extra = [w for w, _ in freq.most_common(PRF_EXPANSION_TERMS)]
    if not extra:
        return []
    augmented = question + " " + " ".join(extra)
    return [r.path for r in fts.search(augmented, limit=opts.limit)]


def _haystack_tfidf_paths(vault: Path, question: str, opts: _PrfOptions) -> list[str]:
    if not (opts.tfidf_rrf and opts.path_to_sid and opts.tfidf_rrf_weight > 0):
        return []
    if opts.docs_tokens is not None:
        return tfidf_corpus_rank_from_tokens(question, opts.docs_tokens)
    return tfidf_corpus_rank_paths(question, opts.path_to_sid, vault)


def _prf_paths(vault: Path, cfg: dict[str, Any], question: str, opts: _PrfOptions) -> list[str]:
    from lib.search import FTS5SearchBackend

    fts = FTS5SearchBackend(vault, cfg)
    paths_or = [r.path for r in fts.search(question, limit=opts.limit)]
    boost = max(1, min(int(opts.rrf_boost_or), MAX_OR_BOOST))
    weighted: list[tuple[list[str], float]] = [(paths_or, 1.0)] * boost

    paths_aug = _feedback_paths(vault, fts, question, opts)
    if paths_aug:
        weighted.append((paths_aug, 1.0))

    paths_tfidf = _haystack_tfidf_paths(vault, question, opts)
    if paths_tfidf:
        weighted.append((paths_tfidf, float(opts.tfidf_rrf_weight)))

    return reciprocal_rank_fusion_weighted(weighted, k=opts.rrf_k)


def prf_or_rrf_paths(
    vault: Path,
    cfg: dict[str, Any],
    question: str,
    **options: Any,
) -> list[str]:
    """
    LME retrieval: RRF of (1) broad OR BM25 (optionally duplicated to weight FTS),
    (2) PRF-augmented query from the top-1 hit, (3) optional haystack TF×IDF.
    Pass ``docs_tokens`` to tokenize each file once per question (faster).
    ``tfidf_rrf_weight`` scales the TF×IDF list (use <1 when BM25 already ranks well).

    Options: ``limit`` (required), ``rrf_k``, ``path_to_sid``, ``tfidf_rrf``,
    ``docs_tokens``, ``rrf_boost_or``, ``tfidf_rrf_weight``.
    """
    return _prf_paths(vault, cfg, question, _PrfOptions(**options))


def prf_or_rrf_paths_with_and(
    vault: Path,
    cfg: dict[str, Any],
    question: str,
    **options: Any,
) -> list[str]:
    """Same as ``prf_or_rrf_paths`` plus optional selective AND query list."""
    from lib.search import FTS5SearchBackend, build_fts_and_query

    opts = _PrfAndOptions(**options)
    base = _prf_paths(vault, cfg, question, opts)
    if not opts.and_rrf:
        return base
    q_and = build_fts_and_query(question)
    if not q_and:
        return base
    paths_and = and_query_paths(FTS5SearchBackend(vault, cfg), q_and, opts.limit)
    if not paths_and:
        return base
    return reciprocal_rank_fusion([base, paths_and], k=opts.rrf_k)

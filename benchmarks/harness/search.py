"""Search functions over a benchmark vault."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.config_loader import deep_merge
from lib.rank_fusion import reciprocal_rank_fusion

from benchmarks.harness.fusion import DEFAULT_RRF_K
from benchmarks.harness.lexical import rerank_paths_lexical
from benchmarks.keys import (
    BACKEND,
    BENCHMARK,
    CHROMADB_BACKEND,
    FTS5_BACKEND,
    GREP_BACKEND,
    HYBRID_BACKEND,
    HYBRID_K,
    SEARCH,
)

HYBRID_CANDIDATE_FACTOR = 4
MIN_HYBRID_CANDIDATES = 20

SearchFn = Callable[[str, int], list[str]]


def _hybrid_search_fn(vault: Path, cfg: dict[str, Any], bcfg: dict[str, Any]) -> SearchFn:
    from lib.search import FTS5SearchBackend

    fts = FTS5SearchBackend(vault, cfg)
    try:
        from lib.search_chromadb import ChromaDBSearchBackend

        chroma = ChromaDBSearchBackend(vault, cfg)
    except Exception:
        chroma = None

    def _hybrid(q: str, limit: int) -> list[str]:
        n = max(limit * HYBRID_CANDIDATE_FACTOR, MIN_HYBRID_CANDIDATES)
        rrf_k = int(bcfg.get(HYBRID_K, DEFAULT_RRF_K))
        paths_a = [r.path for r in fts.search(q, limit=n)]
        paths_b = [r.path for r in chroma.search(q, limit=n)] if chroma else []
        if not paths_b:
            return paths_a[:limit]
        fused = reciprocal_rank_fusion([paths_a, paths_b], k=rrf_k)
        return fused[:limit]

    return _hybrid


def get_benchmark_search_fn(
    vault: Path,
    cfg: dict[str, Any],
    *,
    backend_name: str | None = None,
) -> SearchFn:
    """
    Return callable (query, limit) -> list of vault-relative paths, best first.
    """
    from lib.search import GrepSearchBackend, get_search_backend

    bcfg = (cfg.get(BENCHMARK) or {}).get(SEARCH) or {}
    name = backend_name or bcfg.get(BACKEND, FTS5_BACKEND)

    if bool(bcfg.get("hybrid_enabled")) and name == HYBRID_BACKEND:
        return _hybrid_search_fn(vault, cfg, bcfg)

    if name == GREP_BACKEND:
        be = GrepSearchBackend(vault)
    elif name == CHROMADB_BACKEND:
        cfg_m = deep_merge(cfg, {"mcp": {"search_backend": CHROMADB_BACKEND}})
        be = get_search_backend(vault, cfg_m)
    else:
        be = get_search_backend(vault, cfg)

    def _one(q: str, limit: int) -> list[str]:
        return [r.path for r in be.search(q, limit=limit)]

    return _one


def and_query_paths(fts: Any, query: str, limit: int) -> list[str]:
    """Paths for a pre-built AND query; empty when FTS rejects it."""
    try:
        return [r.path for r in fts.search(query, limit=limit, sanitize_query=False)]
    except Exception:
        return []


def dual_fts_retrieve_paths(
    vault: Path,
    cfg: dict[str, Any],
    question: str,
    *,
    limit: int,
    rrf_k: int = DEFAULT_RRF_K,
) -> list[str]:
    """
    Reciprocal rank fusion of a broad OR query (BM25) and a tight AND query
    built from long content terms — improves ranking without ChromaDB.
    """
    from lib.search import FTS5SearchBackend, build_fts_and_query

    fts = FTS5SearchBackend(vault, cfg)
    paths_or = [r.path for r in fts.search(question, limit=limit)]
    q_and = build_fts_and_query(question)
    if not q_and:
        return paths_or
    paths_and = and_query_paths(fts, q_and, limit)
    if not paths_and:
        return paths_or
    return reciprocal_rank_fusion([paths_or, paths_and], k=rrf_k)


def triple_signal_retrieve_paths(
    vault: Path,
    cfg: dict[str, Any],
    question: str,
    path_to_sid: dict[str, str],
    **options: Any,
) -> list[str]:
    """
    OR (BM25) + AND (selective terms) + full-corpus lexical overlap, fused with RRF.
    Covers cases where the gold session scores low in FTS but still matches the
    question lexically, and cases where MATCH omits a row from the OR shortlist.

    Options: ``limit`` (required), ``rrf_k``.
    """
    return _triple_signal(vault, cfg, question, path_to_sid, _TripleOptions(**options))


@dataclass
class _TripleOptions:
    limit: int
    rrf_k: int = DEFAULT_RRF_K


def _triple_signal(
    vault: Path,
    cfg: dict[str, Any],
    question: str,
    path_to_sid: dict[str, str],
    opts: _TripleOptions,
) -> list[str]:
    from lib.search import FTS5SearchBackend, build_fts_and_query

    fts = FTS5SearchBackend(vault, cfg)
    paths_or = [r.path for r in fts.search(question, limit=opts.limit)]
    lists: list[list[str]] = [paths_or]

    q_and = build_fts_and_query(question)
    if q_and:
        paths_and = and_query_paths(fts, q_and, opts.limit)
        if paths_and:
            lists.append(paths_and)

    all_paths = list(path_to_sid.keys())
    if all_paths:
        lex_order = rerank_paths_lexical(
            question,
            all_paths,
            vault,
            max_paths=len(all_paths),
        )
        lists.append(lex_order)

    if len(lists) == 1:
        return lists[0]
    return reciprocal_rank_fusion(lists, k=opts.rrf_k)

"""Index one question's haystack and retrieve candidate paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lib.config_loader import deep_merge, save_config

from benchmarks.bench_harness import (
    _bench_doc_tokens,
    borda_merge_ranks,
    dual_fts_retrieve_paths,
    fuse_paths_rrf_lexical,
    get_benchmark_search_fn,
    prf_or_rrf_paths_with_and,
    reciprocal_rank_fusion_weighted,
    refine_head_lexical_overlap,
    rerank_paths_lexical,
    tfidf_corpus_rank_from_tokens,
)
from benchmarks.keys import (
    BENCHMARK,
    CHROMADB_BACKEND,
    FTS5_BACKEND,
    GREP_BACKEND,
    HYBRID_BACKEND,
    HYBRID_K,
    SEARCH,
)

DEFAULT_RRF_K = 60
MIN_FETCH = 20
FETCH_PER_TOP_K = 4


def _backend_config(cfg_run: dict[str, Any], backend: str) -> dict[str, Any]:
    search_backend = backend if backend in (CHROMADB_BACKEND, GREP_BACKEND) else FTS5_BACKEND
    cfg_idx = deep_merge(deep_merge(cfg_run, {}), {"mcp": {"search_backend": search_backend}})
    if backend == HYBRID_BACKEND:
        cfg_idx.setdefault(BENCHMARK, {})[SEARCH] = {
            **(cfg_idx.get(BENCHMARK) or {}).get(SEARCH, {}),
            "backend": HYBRID_BACKEND,
            "hybrid_enabled": True,
        }
    return cfg_idx


def _reindex(bench_root: Path, cfg_idx: dict[str, Any], backend: str, be: Any) -> None:
    be.reindex()
    if backend == HYBRID_BACKEND:
        try:
            from lib.search_chromadb import ChromaDBSearchBackend

            ChromaDBSearchBackend(bench_root, cfg_idx).reindex()
        except Exception:
            pass


class QuestionIndex:
    """The search setup over one question's benchmark vault."""

    def __init__(
        self,
        bench_root: Path,
        cfg_run: dict[str, Any],
        path_to_sid: dict[str, str],
        *,
        backend: str,
        reindex: bool,
    ) -> None:
        self._root = bench_root
        self._path_to_sid = path_to_sid
        self._backend = backend
        self._cfg = _backend_config(cfg_run, backend)
        save_config(bench_root, self._cfg)
        self._search_fn = get_benchmark_search_fn(bench_root, self._cfg, backend_name=backend)

        from lib.search import get_search_backend

        be = get_search_backend(bench_root, self._cfg)
        if reindex:
            _reindex(bench_root, self._cfg, backend, be)
        self.settings: dict[str, Any] = (self._cfg.get(BENCHMARK) or {}).get(SEARCH) or {}

    def fetch_count(self, top_k: int, corpus_size: int) -> int:
        return max(
            int(self.settings.get("rerank_top_n", 50)),
            top_k * FETCH_PER_TOP_K,
            MIN_FETCH,
            corpus_size,
        )

    def retrieve(self, question: str, n_fetch: int) -> list[str]:
        """First-stage retrieval plus the optional lexical reorderings."""
        bcfg = self.settings
        paths = self._first_stage(question, n_fetch)
        if bcfg.get("lexical_rrf", False):
            paths = fuse_paths_rrf_lexical(
                question, paths, self._root, rrf_k=int(bcfg.get(HYBRID_K, DEFAULT_RRF_K))
            )
        if bcfg.get("rerank_enabled", False):
            paths = rerank_paths_lexical(question, paths, self._root, max_paths=n_fetch)
        return paths

    def _first_stage(self, question: str, n_fetch: int) -> list[str]:
        bcfg = self.settings
        if self._backend == FTS5_BACKEND and bcfg.get("prf_rrf", True):
            return self._prf_stage(question, n_fetch)
        if self._backend == FTS5_BACKEND and bcfg.get("dual_fts_rrf", False):
            return dual_fts_retrieve_paths(
                self._root,
                self._cfg,
                question,
                limit=n_fetch,
                rrf_k=int(bcfg.get(HYBRID_K, DEFAULT_RRF_K)),
            )
        return self._search_fn(question, n_fetch)

    def _prf_stage(self, question: str, n_fetch: int) -> list[str]:
        bcfg = self.settings
        max_tok = int(bcfg.get("tfidf_max_chars", 80000))
        ht = bool(bcfg.get("tfidf_head_tail", True))
        docs_tokens = {
            rel: _bench_doc_tokens(self._root, rel, max_tok, head_tail=ht)
            for rel in self._path_to_sid
        }
        paths = prf_or_rrf_paths_with_and(
            self._root,
            self._cfg,
            question,
            limit=n_fetch,
            rrf_k=int(bcfg.get(HYBRID_K, DEFAULT_RRF_K)),
            path_to_sid=self._path_to_sid,
            tfidf_rrf=bool(bcfg.get("tfidf_rrf", True)),
            docs_tokens=docs_tokens,
            rrf_boost_or=int(bcfg.get("rrf_boost_or", 2)),
            tfidf_rrf_weight=float(bcfg.get("tfidf_rrf_weight", 1.0)),
            and_rrf=bool(bcfg.get("and_rrf", True)),
        )
        paths = self._late_or_fusion(question, paths, n_fetch)
        if bcfg.get("final_borda", False):
            paths = borda_merge_ranks(paths, tfidf_corpus_rank_from_tokens(question, docs_tokens))
        if bcfg.get("refine_head_lexical", False):
            paths = refine_head_lexical_overlap(
                question, paths, self._root, head=int(bcfg.get("refine_head_n", 40))
            )
        return paths

    def _late_or_fusion(self, question: str, paths: list[str], n_fetch: int) -> list[str]:
        bcfg = self.settings
        late_w = float(bcfg.get("or_late_rrf_weight", 0) or 0)
        if not late_w > 0:
            return paths
        from lib.search import FTS5SearchBackend

        fts_late = FTS5SearchBackend(self._root, self._cfg)
        paths_or_late = [r.path for r in fts_late.search(question, limit=n_fetch)]
        return reciprocal_rank_fusion_weighted(
            [(paths, 1.0), (paths_or_late, late_w)],
            k=int(bcfg.get(HYBRID_K, DEFAULT_RRF_K)),
        )

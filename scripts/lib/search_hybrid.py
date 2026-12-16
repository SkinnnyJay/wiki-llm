"""Hybrid search backend: FTS5 and ChromaDB fused by reciprocal rank."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from lib.choices import HYBRID
from lib.rank_fusion import reciprocal_rank_fusion
from lib.search_fts5 import FTS5SearchBackend
from lib.search_settings import (
    _INT32_MAX,
    DEFAULT_HYBRID_RRF_K,
    MIN_HYBRID_RRF_K,
    _mapping_or_empty,
    _sanitize_int_pragma,
)
from lib.search_types import SearchFilters, SearchResult


class HybridSearchBackend:
    """BM25 + semantic similarity via reciprocal rank fusion."""

    def __init__(self, vault: Path, cfg: dict[str, Any], chroma: Any) -> None:
        self._vault = vault
        self._cfg = cfg
        self._fts = FTS5SearchBackend(vault, cfg)
        self._chroma = chroma
        mcp = _mapping_or_empty(cfg.get("mcp"))
        self._rrf_k = _sanitize_int_pragma(
            mcp.get("hybrid_rrf_k", DEFAULT_HYBRID_RRF_K),
            DEFAULT_HYBRID_RRF_K,
            min_v=MIN_HYBRID_RRF_K,
            max_v=_INT32_MAX,
        )
        self._metrics: Any = None

    def __setattr__(self, name: str, value: Any) -> None:
        object.__setattr__(self, name, value)
        if name == "_metrics":
            if getattr(self, "_fts", None) is not None:
                self._fts._metrics = value  # type: ignore[attr-defined]
            if getattr(self, "_chroma", None) is not None:
                self._chroma._metrics = value  # type: ignore[attr-defined]

    @staticmethod
    def _merge_rrf_results(
        fused_paths: list[str],
        fts_results: list[SearchResult],
        chroma_results: list[SearchResult],
    ) -> list[SearchResult]:
        fts_map = {r.path: r for r in fts_results}
        chroma_map = {r.path: r for r in chroma_results}
        out: list[SearchResult] = []
        for path in fused_paths:
            fts_r = fts_map.get(path)
            chroma_r = chroma_map.get(path)
            if fts_r and chroma_r:
                out.append(
                    SearchResult(
                        path=path,
                        title=fts_r.title or chroma_r.title,
                        snippet=fts_r.snippet,
                        score=max(fts_r.score, chroma_r.score),
                        tags=fts_r.tags if fts_r.tags else chroma_r.tags,
                        wing=fts_r.wing or chroma_r.wing,
                        room=fts_r.room or chroma_r.room,
                    )
                )
            elif fts_r:
                out.append(fts_r)
            elif chroma_r:
                out.append(chroma_r)
        return out

    def search(self, query: str, **options: Any) -> list[SearchResult]:
        """``options`` are the ``SearchFilters`` fields."""
        filters = SearchFilters(**options)
        wide: dict[str, Any] = asdict(filters) | {"limit": max(filters.limit * 4, 20)}
        fts_results = self._fts.search(query, **wide)
        chroma_results = self._chroma.search(query, **wide)
        paths_a = [r.path for r in fts_results]
        paths_b = [r.path for r in chroma_results]
        fused = reciprocal_rank_fusion([paths_a, paths_b], k=self._rrf_k)
        merged = self._merge_rrf_results(fused, fts_results, chroma_results)
        return merged[: filters.limit]

    def find_related(self, page_path: str, *, limit: int = 5) -> list[SearchResult]:
        return self._chroma.find_related(page_path, limit=limit)

    def index_status(self) -> dict[str, Any]:
        return {
            "backend": HYBRID,
            "fts": self._fts.index_status(),
            "chromadb": self._chroma.index_status(),
        }

    def reindex(self) -> dict[str, Any]:
        fts_r = self._fts.reindex()
        chroma_r = self._chroma.reindex()
        return {"backend": HYBRID, "fts": fts_r, "chromadb": chroma_r}

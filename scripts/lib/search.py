"""Pluggable vault search: FTS5 (default, stdlib) and grep (fallback)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.choices import CHROMADB, FTS5, GREP, HYBRID
from lib.config_keys import SEARCH_BACKEND
from lib.rank_fusion import reciprocal_rank_fusion
from lib.search_fts5 import FTS5SearchBackend
from lib.search_grep import GrepSearchBackend
from lib.search_hybrid import HybridSearchBackend
from lib.search_settings import (
    DEFAULT_HYBRID_RRF_K,
    MAX_ROUTE_LEVEL,
    MIN_HYBRID_RRF_K,
    _mapping_or_empty,
)
from lib.search_text import (
    MIN_PICKED_TERMS,
    SHORT_WORD_CHARS,
    _parse_frontmatter,
    _tags_for_file,
    _title_from,
    _walk_vault_md,
    _wing_room_for_file,
    build_fts_and_query,
    prepare_fts5_match_query,
)
from lib.search_types import SearchBackend, SearchFilters, SearchResult

__all__ = [
    "DEFAULT_HYBRID_RRF_K",
    "FALLBACK_BACKEND",
    "MAX_ROUTE_LEVEL",
    "MIN_HYBRID_RRF_K",
    "MIN_PICKED_TERMS",
    "SHORT_WORD_CHARS",
    "VALID_BACKENDS",
    "BackendSelection",
    "FTS5SearchBackend",
    "GrepSearchBackend",
    "HybridSearchBackend",
    "SearchBackend",
    "SearchFilters",
    "SearchResult",
    "_parse_frontmatter",
    "_tags_for_file",
    "_title_from",
    "_walk_vault_md",
    "_wing_room_for_file",
    "build_fts_and_query",
    "get_search_backend",
    "prepare_fts5_match_query",
    "reciprocal_rank_fusion",
    "select_search_backend",
]


FALLBACK_BACKEND: dict[str, str] = {"chromadb": GREP, "hybrid": FTS5}

VALID_BACKENDS: frozenset[str] = frozenset({FTS5, GREP, CHROMADB, HYBRID})


@dataclass(frozen=True)
class BackendSelection:
    """Why the active search backend is the one you got, so callers such as `doctor`
    need not re-derive it.
    """

    requested: str
    active: str
    fallback_reason: str | None = None

    @property
    def fell_back(self) -> bool:
        return self.fallback_reason is not None


def _fallback_backend(vault: Path, cfg: dict[str, Any], fallback: str) -> SearchBackend:
    return GrepSearchBackend(vault) if fallback == GREP else FTS5SearchBackend(vault, cfg)


def _select_chroma_backend(
    vault: Path, cfg: dict[str, Any], requested: str, log: logging.Logger
) -> tuple[SearchBackend, BackendSelection]:
    fallback = FALLBACK_BACKEND[requested]
    try:
        from lib.search_chromadb import ChromaDBSearchBackend

        chroma = ChromaDBSearchBackend(vault, cfg)
    except ImportError:
        log.warning(
            "chromadb not installed; %s falling back to %s. Install: pip install chromadb",
            requested,
            fallback,
        )
        backend = _fallback_backend(vault, cfg, fallback)
        return backend, BackendSelection(requested, fallback, "chromadb-not-installed")
    except Exception as e:
        log.warning(
            "ChromaDB init failed (%s); %s falling back to %s.",
            e,
            requested,
            fallback,
        )
        backend = _fallback_backend(vault, cfg, fallback)
        return backend, BackendSelection(requested, fallback, "chromadb-init-failed")
    if requested == CHROMADB:
        return chroma, BackendSelection(requested, CHROMADB)
    return HybridSearchBackend(vault, cfg, chroma), BackendSelection(requested, HYBRID)


def select_search_backend(
    vault: Path, cfg: dict[str, Any]
) -> tuple[SearchBackend, BackendSelection]:
    """Build the configured backend and report what actually happened."""
    log = logging.getLogger("llm_wiki.search")
    mcp = _mapping_or_empty(cfg.get("mcp"))
    requested = str(mcp.get(SEARCH_BACKEND, FTS5))

    if requested in (CHROMADB, HYBRID):
        return _select_chroma_backend(vault, cfg, requested, log)

    if requested == FTS5:
        return FTS5SearchBackend(vault, cfg), BackendSelection(requested, FTS5)
    if requested == GREP:
        return GrepSearchBackend(vault), BackendSelection(requested, GREP)

    log.warning("unknown mcp.search_backend %r; using grep.", requested)
    return GrepSearchBackend(vault), BackendSelection(requested, GREP, "unknown-backend")


def get_search_backend(vault: Path, cfg: dict[str, Any]) -> SearchBackend:
    """Backwards-compatible wrapper; prefer select_search_backend()."""
    return select_search_backend(vault, cfg)[0]

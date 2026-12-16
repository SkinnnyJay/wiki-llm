"""Searching and pruning session memory files."""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.choices import MEMORY
from lib.layout import MEMORY_REL_PREFIX
from lib.search import SearchResult, get_search_backend
from lib.session_memory_files import (
    _match_session_filter,
    _resolve_sessions,
    _session_paths,
    memory_dir,
)


@dataclass(frozen=True)
class RecallOptions:
    """Keyword options accepted by ``memory_recall``."""

    session_id: str | None = None
    tag: str | None = None
    limit: int = 5
    wing: str | None = None
    room: str | None = None


@dataclass(frozen=True)
class PruneOptions:
    """Keyword options accepted by ``memory_prune``."""

    session_id: str | None = None
    tag: str | None = None
    older_than_days: int | None = None
    keep: int | None = None
    dry_run: bool = False


def memory_recall(
    vault: Path,
    cfg: dict[str, Any],
    query: str,
    **options: Any,
) -> list[SearchResult]:
    """Search session memory. ``options`` are the ``RecallOptions`` fields."""
    opts = RecallOptions(**options)
    backend = get_search_backend(vault, cfg)
    raw = backend.search(
        query,
        limit=opts.limit * 4,
        tag=opts.tag,
        scope=MEMORY,
        wing=opts.wing,
        room=opts.room,
    )
    if not opts.session_id:
        return raw[: opts.limit]
    stems = {
        p.stem
        for p in _session_paths(memory_dir(vault, cfg))
        if _match_session_filter(p.stem, opts.session_id)
    }
    out: list[SearchResult] = []
    for r in raw:
        for stem in stems:
            if r.path.startswith(f"{MEMORY_REL_PREFIX}{stem}"):
                out.append(r)
                break
    return out[: opts.limit]


def _prune_candidates(pool: list[Path], opts: PruneOptions) -> list[Path]:
    if opts.older_than_days is not None:
        now = datetime.datetime.now(datetime.timezone.utc).timestamp()
        cutoff = now - opts.older_than_days * 86400
        return [p for p in pool if p.stat().st_mtime < cutoff]
    if opts.keep is not None and opts.keep >= 0:
        newest_first = sorted(pool, key=lambda p: p.stat().st_mtime, reverse=True)
        return newest_first[opts.keep :]
    if opts.session_id or opts.tag:
        return list(pool)
    raise ValueError("memory prune: specify --older-than, --keep, or --session-id / --tag")


def memory_prune(vault: Path, cfg: dict[str, Any], **options: Any) -> dict[str, Any]:
    """Delete session memory files. Requires at least one of: older_than_days, keep, or
    session_id. ``options`` are the ``PruneOptions`` fields."""
    opts = PruneOptions(**options)
    mem_root = memory_dir(vault, cfg)
    if not mem_root.is_dir():
        return {"deleted": [], "dry_run": opts.dry_run}
    # Never widen an empty match to "all sessions": a mistyped --session-id would wipe everything.
    pool = _resolve_sessions(vault, cfg, session_id=opts.session_id, tag=opts.tag)
    deleted: list[str] = []
    for p in _prune_candidates(pool, opts):
        rel = p.relative_to(vault).as_posix()
        if not opts.dry_run:
            p.unlink(missing_ok=True)
        deleted.append(rel)
    return {"deleted": deleted, "dry_run": opts.dry_run}


def auto_prune_if_needed(vault: Path, cfg: dict[str, Any]) -> None:
    mem = cfg.get(MEMORY) or {}
    max_s = mem.get("max_sessions")
    if not isinstance(max_s, int) or max_s <= 0:
        return
    mem_root = memory_dir(vault, cfg)
    paths = sorted(_session_paths(mem_root), key=lambda p: p.stat().st_mtime)
    if len(paths) <= max_s:
        return
    to_delete = paths[: len(paths) - max_s]
    for p in to_delete:
        p.unlink(missing_ok=True)

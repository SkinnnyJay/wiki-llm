"""Per-session memory files under raw/memory/<session-id>.md."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.fields import CREATED, ROUNDS, SESSION_ID, TAGS, UPDATED
from lib.session_memory_files import (
    _FM_END,
    _ROUNDS_MARKER,
    _SECTION_AGENT,
    _SECTION_COMPACT,
    _dump_frontmatter,
    _fm_tags,
    _merge_tags,
    _parse_simple_frontmatter,
    _resolve_sessions,
    _utc_now,
    memory_dir,
    memory_enabled,
    resolve_current_session,
    resolve_session_arg,
    sanitize_session_id,
)
from lib.session_memory_query import (
    PruneOptions,
    RecallOptions,
    auto_prune_if_needed,
    memory_prune,
    memory_recall,
)
from lib.text_formats import DECODE_REPLACE, UTF8

__all__ = [
    "MAX_PREVIEW_CHARS",
    "PruneOptions",
    "RecallOptions",
    "SaveOptions",
    "_FM_END",
    "auto_prune_if_needed",
    "memory_dir",
    "memory_enabled",
    "memory_list",
    "memory_log_round",
    "memory_prune",
    "memory_recall",
    "memory_save",
    "memory_show",
    "resolve_current_session",
    "resolve_session_arg",
    "sanitize_session_id",
]

MAX_PREVIEW_CHARS = 500


@dataclass(frozen=True)
class SaveOptions:
    """Keyword options accepted by ``memory_save``."""

    summary: str | None = None
    compact_summary: str | None = None
    tags: list[str] | None = None
    metadata: dict[str, Any] | None = None


def _open_session(vault: Path, cfg: dict[str, Any], session_id: str) -> tuple[str, Path]:
    if not memory_enabled(cfg):
        raise RuntimeError("memory.enabled is false in config")
    sid = sanitize_session_id(session_id)
    mem_root = memory_dir(vault, cfg)
    mem_root.mkdir(parents=True, exist_ok=True)
    return sid, mem_root / f"{sid}.md"


def _load_session(path: Path, sid: str, now: str) -> tuple[dict[str, str], str]:
    """Existing frontmatter and body (empty for a new session), stamped with ``now``."""
    if path.is_file():
        text = path.read_text(encoding=UTF8, errors=DECODE_REPLACE)
        fm, body = _parse_simple_frontmatter(text)
    else:
        fm, body = {}, ""
    fm.setdefault(SESSION_ID, sid)
    fm.setdefault(CREATED, now)
    fm[UPDATED] = now
    return fm, body


def _with_skeleton(body: str, sid: str) -> str:
    if not body.strip():
        return (
            f"# Session {sid}\n\n{_SECTION_COMPACT}\n\n\n{_SECTION_AGENT}\n\n\n{_ROUNDS_MARKER}\n"
        )
    if _ROUNDS_MARKER not in body:
        return body.rstrip() + f"\n\n{_ROUNDS_MARKER}\n"
    return body


def _write_session(
    vault: Path, cfg: dict[str, Any], path: Path, fm: dict[str, str], body: str
) -> Path:
    path.write_text(_dump_frontmatter(fm) + body, encoding=UTF8)
    auto_prune_if_needed(vault, cfg)
    return path


def memory_save(
    vault: Path,
    cfg: dict[str, Any],
    session_id: str,
    **options: Any,
) -> Path:
    """Create or update a session file. ``options`` are the ``SaveOptions`` fields."""
    opts = SaveOptions(**options)
    sid, path = _open_session(vault, cfg, session_id)
    fm, body = _load_session(path, sid, _utc_now())
    if opts.tags:
        fm[TAGS] = _merge_tags(fm.get(TAGS, ""), opts.tags)
    if opts.metadata is not None:
        fm["meta_json"] = json.dumps(opts.metadata, ensure_ascii=False)
    body = _with_skeleton(body, sid)
    if opts.compact_summary is not None:
        body = _replace_section(body, _SECTION_COMPACT, opts.compact_summary.strip())
    if opts.summary is not None:
        body = _replace_section(body, _SECTION_AGENT, opts.summary.strip())
    rounds = len(re.findall(r"\*\*[^*]+\*\* \| Round \d+", body))
    fm[ROUNDS] = str(rounds)
    return _write_session(vault, cfg, path, fm, body)


def _replace_section(body: str, heading: str, content: str) -> str:
    if heading not in body:
        if _ROUNDS_MARKER in body:
            idx = body.index(_ROUNDS_MARKER)
            insert = f"{heading}\n\n{content}\n\n"
            return body[:idx] + insert + body[idx:]
        return body.rstrip() + f"\n\n{heading}\n\n{content}\n"
    i = body.index(heading) + len(heading)
    rest = body[i:]
    m = re.search(r"\n(?:## |<!-- )", rest)
    if m:
        return body[:i] + f"\n\n{content}\n" + rest[m.start() :]
    return body[:i] + f"\n\n{content}\n"


def memory_log_round(
    vault: Path,
    cfg: dict[str, Any],
    session_id: str,
    *,
    message_preview: str | None = None,
) -> Path:
    sid, path = _open_session(vault, cfg, session_id)
    preview = (message_preview or "").strip()
    if len(preview) > MAX_PREVIEW_CHARS:
        preview = preview[:497] + "..."
    now = _utc_now()
    fm, body = _load_session(path, sid, now)
    try:
        n = int(fm.get(ROUNDS, "0") or "0")
    except ValueError:
        n = 0
    n += 1
    fm[ROUNDS] = str(n)
    body = _with_skeleton(body, sid)
    block = f"\n---\n\n**{now}** | Round {n}\n\n{preview}\n"
    if _ROUNDS_MARKER in body:
        body = body.replace(_ROUNDS_MARKER, _ROUNDS_MARKER + block, 1)
    else:
        body = body.rstrip() + block
    return _write_session(vault, cfg, path, fm, body)


def memory_list(
    vault: Path,
    cfg: dict[str, Any],
    *,
    session_id: str | None = None,
    tag: str | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in _resolve_sessions(vault, cfg, session_id=session_id, tag=tag):
        text = p.read_text(encoding=UTF8, errors=DECODE_REPLACE)
        fm, _ = _parse_simple_frontmatter(text)
        st = p.stat()
        rows.append(
            {
                "session_id": p.stem,
                "path": p.relative_to(vault).as_posix(),
                "created": fm.get(CREATED, ""),
                "updated": fm.get(UPDATED, ""),
                "tags": _fm_tags(fm),
                "rounds": int(fm.get(ROUNDS, "0") or "0"),
                "mtime": st.st_mtime,
            }
        )
    rows.sort(key=lambda r: r.get("mtime", 0), reverse=True)
    return rows


def memory_show(vault: Path, cfg: dict[str, Any], session_id: str) -> str:
    sid = sanitize_session_id(session_id)
    path = memory_dir(vault, cfg) / f"{sid}.md"
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return path.read_text(encoding=UTF8, errors=DECODE_REPLACE)

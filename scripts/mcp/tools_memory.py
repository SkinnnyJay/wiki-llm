"""MCP session memory tool handlers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp.ctx import get_cfg, no_vault, require_vault, vault_ok
from mcp.params import split_csv, spread_params


def _memory_disabled() -> dict[str, Any]:
    return {"skipped": True, "reason": "memory.enabled is false"}


def _session_id(vault: Path, session_id: str, current: bool) -> tuple[str, dict[str, Any] | None]:
    """The session to act on, or the error result that explains why there is none."""
    from lib import session_memory as mem

    try:
        sid = mem.resolve_current_session(vault) if current else session_id.strip()
        if not sid:
            return "", {"error": "Pass session_id or current=true"}
    except (ValueError, FileNotFoundError) as e:
        return "", {"error": str(e)}
    return sid, None


@dataclass
class MemorySaveParams:
    session_id: str = ""
    summary: str = ""
    compact_summary: str = ""
    tags: str = ""
    current: bool = False
    metadata: str = ""


@spread_params(MemorySaveParams)
def tool_memory_save(params: MemorySaveParams) -> dict[str, Any]:
    """Update session memory markdown. Prefer CLI when local."""
    from lib import session_memory as mem

    if not vault_ok():
        return no_vault()
    vault = require_vault()
    if not mem.memory_enabled(get_cfg()):
        return _memory_disabled()
    sid, problem = _session_id(vault, params.session_id, params.current)
    if problem is not None:
        return problem
    tag_list = split_csv(params.tags) if params.tags else None
    meta = None
    if params.metadata.strip():
        try:
            meta = json.loads(params.metadata)
        except json.JSONDecodeError:
            return {"error": "metadata must be valid JSON"}
    path = mem.memory_save(
        vault,
        get_cfg(),
        sid,
        summary=params.summary or None,
        compact_summary=params.compact_summary or None,
        tags=tag_list,
        metadata=meta,
    )
    return {"path": path.relative_to(vault).as_posix(), "ok": True}


def tool_memory_log(
    session_id: str = "",
    current: bool = False,
    message_preview: str = "",
) -> dict[str, Any]:
    """Append a conversation round to session memory. Prefer CLI when local."""
    from lib import session_memory as mem

    if not vault_ok():
        return no_vault()
    vault = require_vault()
    if not mem.memory_enabled(get_cfg()):
        return _memory_disabled()
    sid, problem = _session_id(vault, session_id, current)
    if problem is not None:
        return problem
    path = mem.memory_log_round(
        vault,
        get_cfg(),
        sid,
        message_preview=message_preview or None,
    )
    return {"path": path.relative_to(vault).as_posix(), "ok": True}


def tool_memory_prune(
    session_id: str = "",
    tag: str = "",
    older_than_days: int = 0,
    keep: int = 0,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Delete session memory files."""
    from lib import session_memory as mem

    if not vault_ok():
        return no_vault()
    vault = require_vault()
    if not mem.memory_enabled(get_cfg()):
        return _memory_disabled()
    try:
        out = mem.memory_prune(
            vault,
            get_cfg(),
            session_id=session_id or None,
            tag=tag or None,
            older_than_days=older_than_days if older_than_days > 0 else None,
            keep=keep if keep > 0 else None,
            dry_run=dry_run,
        )
    except ValueError as e:
        return {"error": str(e)}
    return out


def tool_memory_list(session_id: str = "", tag: str = "") -> dict[str, Any]:
    """List session memory files."""
    from lib import session_memory as mem

    if not vault_ok():
        return no_vault()
    vault = require_vault()
    rows = mem.memory_list(vault, get_cfg(), session_id=session_id or None, tag=tag or None)
    return {"sessions": rows, "count": len(rows)}


def tool_memory_show(session_id: str = "", current: bool = False) -> dict[str, Any]:
    """Read one session memory file."""
    from lib import session_memory as mem

    if not vault_ok():
        return no_vault()
    vault = require_vault()
    sid, problem = _session_id(vault, session_id, current)
    if problem is not None:
        return problem
    try:
        text = mem.memory_show(vault, get_cfg(), sid)
    except FileNotFoundError as e:
        return {"error": str(e)}
    return {"content": text, "session_id": sid}


def tool_memory_recall(
    query: str,
    session_id: str = "",
    tag: str = "",
    limit: int = 5,
    current: bool = False,
) -> dict[str, Any]:
    """Search session memories (scope=memory). Prefer CLI when local."""
    from lib import session_memory as mem

    if not vault_ok():
        return no_vault()
    vault = require_vault()
    if not query.strip():
        return {"error": "query required"}
    sf = None
    if current:
        try:
            sf = mem.resolve_current_session(vault)
        except (ValueError, FileNotFoundError) as e:
            return {"error": str(e)}
    elif session_id.strip():
        sf = session_id.strip()
    results = mem.memory_recall(
        vault,
        get_cfg(),
        query.strip(),
        session_id=sf,
        tag=tag or None,
        limit=limit,
    )
    return {"results": [r.to_dict() for r in results], "count": len(results)}

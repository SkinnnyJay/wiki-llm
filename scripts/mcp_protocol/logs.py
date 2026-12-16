"""Structured stderr logging for the MCP transports."""

from __future__ import annotations

import logging

logger = logging.getLogger("llm_wiki_mcp")


def _mcp_log_extra(
    *,
    request_id: str | int | float | None = None,
    method: str | None = None,
    tool: str | None = None,
    cancelled_request_id: str | int | float | None = None,
) -> dict[str, str | int | float]:
    """Keyword fields merged into LogRecord (for aggregators); keys avoid LogRecord builtins."""
    d: dict[str, str | int | float] = {}
    if request_id is not None:
        d["mcp_request_id"] = request_id
    if method:
        d["mcp_method"] = method
    if tool:
        d["mcp_tool"] = tool
    if cancelled_request_id is not None:
        d["mcp_cancelled_request_id"] = cancelled_request_id
    return d


def _mcp_log_line(msg: str, **fields: object) -> str:
    """Human-readable suffix with key=value pairs for stderr (works without custom formatters)."""
    tail = " ".join(f"{k}={v!r}" for k, v in fields.items() if v is not None)
    return f"{msg} | {tail}" if tail else msg

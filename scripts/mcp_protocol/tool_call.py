"""The ``tools/call`` method: validate, run the handler, record metrics."""

from __future__ import annotations

import json
import time
from typing import Any

from lib import fields
from mcp import ctx as _ctx
from script_common import NAME_KEY

from mcp_protocol.arguments import _prepare_tool_arguments
from mcp_protocol.envelopes import (
    INVALID_PARAMS,
    METHOD_NOT_FOUND,
    SERVER_ERROR,
    error_response,
    result_response,
)
from mcp_protocol.logs import _mcp_log_extra, _mcp_log_line, logger

TOOLS_CALL = "tools/call"
MAX_ERROR_CHARS = 200
ERROR_TAG = fields.ERROR


def _sanitize_tool_error_message(_exc: BaseException) -> str:
    return "Tool error — see server logs for details."


def _maybe_truncate_json_text(text: str, max_chars: int) -> str:
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n... [truncated by mcp.max_response_chars]"


def call_tool(req_id: Any, params: Any, active: dict[str, Any]) -> dict[str, Any]:
    tool_name = params.get(NAME_KEY)
    raw_args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
    if tool_name not in active:
        logger.info(
            _mcp_log_line("mcp tools/call unknown tool", tool=tool_name),
            extra=_mcp_log_extra(request_id=req_id, method=TOOLS_CALL, tool=str(tool_name)),
        )
        return error_response(req_id, METHOD_NOT_FOUND, f"Unknown or disabled tool: {tool_name}")
    schema = active[tool_name]["input_schema"]
    tool_args, prep_err = _prepare_tool_arguments(tool_name, raw_args, schema)
    if prep_err:
        logger.info(
            _mcp_log_line("mcp tools/call invalid params", tool=tool_name, detail=prep_err),
            extra=_mcp_log_extra(request_id=req_id, method=TOOLS_CALL, tool=str(tool_name)),
        )
        return error_response(req_id, INVALID_PARAMS, prep_err)
    return _run_handler(req_id, tool_name, active[tool_name]["handler"], tool_args)


def _response_limit() -> int:
    try:
        return int(_ctx.mcp_cfg().get("max_response_chars") or 0)
    except (TypeError, ValueError):
        return 0


def _run_handler(
    req_id: Any, tool_name: str, handler: Any, tool_args: dict[str, Any]
) -> dict[str, Any]:
    started = time.monotonic()
    try:
        result = handler(**tool_args)
        elapsed = round((time.monotonic() - started) * 1000, 1)
        metrics = _ctx.get_metrics()
        if metrics is not None:
            metrics.record("mcp.tool_call", elapsed, meta={"tool": tool_name}, tags=["mcp"])
        text = json.dumps(result, indent=2, default=str)
        text = _maybe_truncate_json_text(text, _response_limit())
        return result_response(req_id, {"content": [{"type": fields.TEXT, "text": text}]})
    except Exception as e:
        return _handler_failed(req_id, tool_name, e)


def _handler_failed(req_id: Any, tool_name: str, exc: Exception) -> dict[str, Any]:
    logger.exception(
        _mcp_log_line("mcp tool error", tool=tool_name, request_id=req_id),
        extra=_mcp_log_extra(request_id=req_id, method=TOOLS_CALL, tool=str(tool_name)),
    )
    metrics = _ctx.get_metrics()
    if metrics is not None:
        metrics.record(
            "mcp.tool_error",
            1,
            meta={"tool": tool_name, "error": str(exc)[:MAX_ERROR_CHARS]},
            tags=["mcp", ERROR_TAG],
        )
    return error_response(req_id, SERVER_ERROR, _sanitize_tool_error_message(exc))

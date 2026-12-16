#!/usr/bin/env python3
"""
llm-wiki MCP Server — stdio JSON-RPC transport (zero external deps).

Install:
  claude mcp add llm-wiki -- python3 /path/to/wiki-llm/scripts/mcp_server.py [--vault
  /path/to/vault]

Exposes vault read, write, search, and knowledge-graph tools over MCP.

Tool handlers live under :mod:`mcp.tools_read`, :mod:`mcp.tools_kg`, and
:mod:`mcp.tools_write`. Runtime state is :mod:`mcp.ctx`.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from lib.mcp_cli import MCP_DISABLED_MESSAGE, mcp_enabled
from lib.version import __version__
from mcp import ctx as _ctx
from mcp.tools_kg import (  # noqa: F401 - public compatibility aliases
    tool_wiki_find_connections,
    tool_wiki_kg_add,
    tool_wiki_kg_invalidate,
    tool_wiki_kg_query,
    tool_wiki_kg_rebuild,
    tool_wiki_kg_stats,
    tool_wiki_kg_timeline,
    tool_wiki_kg_traverse,
)
from mcp.tools_read import (  # noqa: F401 - public compatibility aliases
    tool_memory_list,
    tool_memory_recall,
    tool_memory_show,
    tool_wiki_agent_diary_read,
    tool_wiki_benchmark_suites,
    tool_wiki_check_duplicate,
    tool_wiki_doctor,
    tool_wiki_find_related,
    tool_wiki_git_status,
    tool_wiki_graph,
    tool_wiki_list_topics,
    tool_wiki_metrics_query,
    tool_wiki_metrics_stats,
    tool_wiki_raw_validate,
    tool_wiki_read_page,
    tool_wiki_search,
    tool_wiki_search_index_status,
    tool_wiki_status,
    tool_wiki_validate,
    tool_wiki_wake_up,
)
from mcp.tools_registry import READ_ONLY_TOOL_NAMES, TOOLS
from mcp.tools_write import (  # noqa: F401 - public compatibility aliases
    tool_memory_log,
    tool_memory_prune,
    tool_memory_save,
    tool_wiki_agent_diary_append,
    tool_wiki_benchmark_run,
    tool_wiki_build_site,
    tool_wiki_configure,
    tool_wiki_graph_build,
    tool_wiki_ingest,
    tool_wiki_reindex,
)
from mcp_protocol.arguments import (
    _prepare_tool_arguments as _prepare_tool_arguments,
)
from mcp_protocol.envelopes import (
    METHOD_NOT_FOUND,
    SERVER_ERROR,
    error_response,
    result_response,
)
from mcp_protocol.logs import _mcp_log_extra, _mcp_log_line, logger
from mcp_protocol.stdio import serve_stdio
from mcp_protocol.tool_call import (
    TOOLS_CALL,
    call_tool,
)
from mcp_protocol.tool_call import (
    _maybe_truncate_json_text as _maybe_truncate_json_text,
)
from mcp_protocol.tool_call import (
    _sanitize_tool_error_message as _sanitize_tool_error_message,
)
from script_common import (
    DESCRIPTION_KEY,
    MAIN_MODULE,
    PLUGIN_NAME,
    VAULT_FLAG,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s [llm-wiki-mcp] %(message)s",
    stream=sys.stderr,
)
MCP_PROTOCOL_VERSION = "2025-11-25"
MCP_LEGACY_PROTOCOL_VERSION = "2024-11-05"
MCP_SUPPORTED_PROTOCOL_VERSIONS = frozenset({MCP_PROTOCOL_VERSION, MCP_LEGACY_PROTOCOL_VERSION})

# Reject oversized JSON-RPC lines on the stdio transport.
_MAX_JSON_RPC_LINE_BYTES = 32 * 1024 * 1024


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="llm-wiki MCP server")
    p.add_argument(VAULT_FLAG, metavar="PATH", help="Override vault path")
    args, _ = p.parse_known_args()
    return args


# mcp.ctx is the only owner of runtime state. These are read-only proxies: writing a copy back
# can overwrite a concurrent wiki_configure.
_MIRRORED_STATE = ("_vault", "_cfg", "_metrics", "_search", "_kg")


def __getattr__(name: str) -> Any:
    """Read-only view of ctx state for legacy ``mcp_server._vault``-style access."""
    if name in _MIRRORED_STATE:
        return getattr(_ctx, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _require_vault() -> Path:
    return _ctx.require_vault()


def initialize(vault: Path | None = None, *, require_enabled: bool = False) -> bool:
    """Initialize vault-backed services on first use.

    Importing this module is intentionally side-effect free so library consumers
    can inspect or reuse the MCP protocol even when ``mcp.enabled`` is false.
    Entry points pass ``require_enabled=True`` and retain the historical
    non-zero exit behavior.
    """
    if _ctx._vault is not None and (vault is None or _ctx._vault.resolve() == vault.resolve()):
        return mcp_enabled(_ctx._cfg)

    if vault is not None:
        _ctx.init_runtime(vault=vault)
    else:
        args = _parse_args()
        _ctx.init_runtime(vault_override=args.vault)
    return mcp_enabled(_ctx._cfg)


def set_metrics(metrics: Any) -> None:
    """Replace the active metrics recorder (primarily for embedding and tests)."""
    _ctx.set_metrics(metrics)


def build_active_tools(
    cfg: dict[str, Any], registry: dict[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Filter the registry according to MCP mode and feature gates."""
    from mcp.registry import build_active_tools as _build_active_tools

    return _build_active_tools(cfg, registry, READ_ONLY_TOOL_NAMES)


def get_active_tools() -> dict[str, dict[str, Any]]:
    return build_active_tools(_ctx._cfg, TOOLS)


def _negotiated_protocol_version(params: object) -> str:
    """Use the client's supported legacy revision when it explicitly requests it."""
    if isinstance(params, dict) and params.get("protocolVersion") == MCP_LEGACY_PROTOCOL_VERSION:
        return MCP_LEGACY_PROTOCOL_VERSION
    return MCP_PROTOCOL_VERSION


def handle_request(request: dict[str, Any]) -> dict[str, Any] | None:
    if not initialize():
        return error_response(request.get("id"), SERVER_ERROR, MCP_DISABLED_MESSAGE)
    method = request.get("method", "")
    params = request.get("params", {})
    req_id = request.get("id")

    if method == "notifications/initialized":
        return None
    if method == "notifications/cancelled":
        _log_cancelled(params)
        return None
    if method == TOOLS_CALL:
        return call_tool(req_id, params, get_active_tools())
    return _describe(method, params, req_id)


def _log_cancelled(params: object) -> None:
    rid = reason = None
    if isinstance(params, dict):
        rid = params.get("requestId")
        reason = params.get("reason")
    logger.info(
        _mcp_log_line("mcp notifications/cancelled", requestId=rid, reason=reason),
        extra=_mcp_log_extra(cancelled_request_id=rid, method="notifications/cancelled"),
    )


def _describe(method: object, params: object, req_id: Any) -> dict[str, Any]:
    """The handshake and tool listing methods; anything else is unknown."""
    if method == "initialize":
        return result_response(
            req_id,
            {
                "protocolVersion": _negotiated_protocol_version(params),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": PLUGIN_NAME, "version": __version__},
            },
        )
    if method == "tools/list":
        tool_list = [
            {
                "name": name,
                "description": t[DESCRIPTION_KEY],
                "inputSchema": t["input_schema"],
            }
            for name, t in get_active_tools().items()
        ]
        return result_response(req_id, {"tools": tool_list})
    logger.info(
        _mcp_log_line("mcp unknown method", method=method, request_id=req_id),
        extra=_mcp_log_extra(request_id=req_id, method=str(method)),
    )
    return error_response(req_id, METHOD_NOT_FOUND, f"Unknown method: {method}")


def main() -> None:
    if not initialize(require_enabled=True):
        logger.error(MCP_DISABLED_MESSAGE)
        raise SystemExit(1)
    vault = _require_vault()
    logger.info("llm-wiki MCP server starting (vault: %s)...", vault)
    serve_stdio(handle_request, _MAX_JSON_RPC_LINE_BYTES)


if __name__ == MAIN_MODULE:
    main()

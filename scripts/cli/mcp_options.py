"""Where the HTTP MCP listener binds, from CLI flags and config.json."""

from __future__ import annotations

import argparse
from typing import Any

from cli import defaults, keys

DEFAULT_MCP_HTTP_PORT = 8891


def mcp_port_of(args: argparse.Namespace) -> int | None:
    """`mcp start --port N` (sub-parser) wins over `mcp --port N start` (parent)."""
    return getattr(args, "mcp_start_port", None) or getattr(args, "mcp_port", None)


def mcp_host_of(args: argparse.Namespace) -> str | None:
    """`mcp start --host H` (sub-parser) wins over `mcp --host H start` (parent)."""
    got = getattr(args, "mcp_start_host", None) or getattr(args, "mcp_host", None)
    return str(got) if got else None


def mcp_endpoint(args: argparse.Namespace, cfg: dict[str, Any]) -> tuple[str, int]:
    """Host and port, falling back to config.json and then the loopback defaults."""
    mcp_cfg = cfg.get("mcp") or {}
    port = mcp_port_of(args)
    if port is None:
        port = int(mcp_cfg.get(keys.PORT) or DEFAULT_MCP_HTTP_PORT)
    host = mcp_host_of(args) or mcp_cfg.get(keys.HOST) or defaults.LOOPBACK_HOST
    return str(host), port

"""Argparse definitions for the mcp commands."""

from __future__ import annotations

import argparse
from pathlib import Path

from cli import flags, words
from cli.arguments import port_number
from cli.mcp_commands import cmd_mcp
from cli.parsers.options import add_switch


def add_mcp(sub: argparse._SubParsersAction) -> None:
    pmcp = sub.add_parser(
        "mcp",
        help="Start the MCP server (stdio JSON-RPC by default, or HTTP with --transport sse)",
    )
    pmcp.add_argument(
        "--transport",
        dest="mcp_transport",
        default=None,
        choices=(words.STDIO, "sse"),
        help="stdio (default) or sse (HTTP POST JSON-RPC on --port)",
    )
    pmcp.add_argument(
        flags.PORT,
        dest="mcp_port",
        type=port_number,
        default=None,
        help="Port for --transport sse (default: config mcp.port or 8891)",
    )
    pmcp.add_argument(
        flags.HOST,
        dest="mcp_host",
        default=None,
        help="Bind address for --transport sse (default: config mcp.host or 127.0.0.1)",
    )
    pmcp_sub = pmcp.add_subparsers(dest="mcp_sub")
    pmcp_install = pmcp_sub.add_parser(
        "install", help="Write MCP config for Claude Code / Cursor discovery"
    )
    pmcp_install.add_argument(
        "--project",
        type=Path,
        help="Write Cursor config under this project instead of the plugin root (requires --force)",
    )
    add_switch(
        pmcp_install, flags.FORCE, help="Allow replacing an existing llm-wiki Cursor MCP entry"
    )
    pmcp_start = pmcp_sub.add_parser(
        words.START,
        help="Ensure HTTP MCP (--transport sse) is listening; start in background if needed",
    )
    # Distinct dests, or argparse copy-back clobbers the parent --port/--host with None.
    pmcp_start.add_argument(
        flags.PORT,
        dest="mcp_start_port",
        type=port_number,
        default=None,
        help="Port (default: config mcp.port or 8891)",
    )
    pmcp_start.add_argument(
        flags.HOST,
        dest="mcp_start_host",
        default=None,
        help="Bind address (default: config mcp.host or 127.0.0.1)",
    )
    pmcp.set_defaults(func=cmd_mcp)

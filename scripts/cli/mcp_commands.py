"""MCP server CLI (stdio / SSE) and install."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from lib.config_loader import load_config
from lib.mcp_cli import cli_exit_if_mcp_disabled
from lib.paths import plugin_root, resolve_vault

from cli import defaults, flags, keys, words
from cli.mcp_background import _mcp_start_background
from cli.mcp_config import InstallRefused, install_claude_entry, install_cursor_entry
from cli.mcp_options import DEFAULT_MCP_HTTP_PORT, mcp_endpoint, mcp_host_of, mcp_port_of

__all__ = ["DEFAULT_MCP_HTTP_PORT", "cmd_mcp", "mcp_host_of", "mcp_port_of"]


def cmd_mcp(args: argparse.Namespace) -> int:
    sub = getattr(args, "mcp_sub", None)
    if sub == "install":
        return _mcp_install(args)
    if sub == words.START:
        return _mcp_start_background(args)
    vault = resolve_vault(override=getattr(args, keys.VAULT, None))
    cfg = load_config(vault)
    blocked = cli_exit_if_mcp_disabled(cfg)
    if blocked is not None:
        return blocked
    os.environ[defaults.VAULT_ENV] = str(vault.resolve())
    transport = getattr(args, "mcp_transport", None) or (cfg.get("mcp") or {}).get(
        "transport", words.STDIO
    )
    if str(transport).lower() == "sse":
        from mcp_sse import run_sse_server

        host, port = mcp_endpoint(args, cfg)
        run_sse_server(vault, port=int(port), host=host)
        return 0
    from mcp_server import main as mcp_main

    mcp_main()
    return 0


def _server_entry(args: argparse.Namespace) -> dict[str, object]:
    server_path = str((plugin_root() / defaults.SCRIPTS_DIR / "mcp_server.py").resolve())
    vault_arg = getattr(args, keys.VAULT, None)
    if vault_arg is not None and not isinstance(vault_arg, (str, Path)):
        raise InstallRefused(f"{flags.VAULT} must be a path")
    entry_args = [server_path]
    if vault_arg:
        entry_args.extend([flags.VAULT, str(Path(vault_arg).resolve())])
    return {"command": "python3", "args": entry_args}


def _cursor_target(args: argparse.Namespace) -> tuple[Path, bool]:
    """The project whose Cursor config is written, and whether `--force` was given."""
    project = getattr(args, "project", None)
    force = getattr(args, keys.FORCE, False)
    if project is not None and not isinstance(project, (str, Path)):
        raise InstallRefused("--project must be a path")
    if not isinstance(force, bool):
        raise InstallRefused(f"{flags.FORCE} must be a boolean")
    if project and not force:
        raise InstallRefused(
            "--project requires --force to avoid modifying an unintended Cursor project."
        )
    cursor_root = Path(project).resolve() if project else plugin_root()
    if not cursor_root.is_dir():
        raise InstallRefused(f"Cursor project directory does not exist: {cursor_root}")
    return cursor_root, force


def _mcp_install(args: argparse.Namespace) -> int:
    """Write MCP config so Claude Code / Cursor can discover the server."""
    try:
        entry = _server_entry(args)
        cursor_root, force = _cursor_target(args)
        install_cursor_entry(cursor_root / ".cursor" / "mcp.json", entry, force=force)
        claude_cfg = Path.home() / ".claude" / "claude_desktop_config.json"
        if claude_cfg.parent.exists():
            install_claude_entry(claude_cfg, entry)
    except InstallRefused as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0

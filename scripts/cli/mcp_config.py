"""Adding the llm-wiki server to user-owned MCP client config files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

from cli import defaults
from cli.output import report_written

CURSOR = "Cursor"


class InstallRefused(Exception):
    """A user-owned file or argument that `mcp install` will not act on."""


def _load_mcp_config_object(path: Path) -> dict[str, object]:
    """Decode a user-owned MCP config without permitting malformed root shapes."""
    try:
        decoded = cast(object, json.loads(path.read_text(encoding=defaults.ENCODING)))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(str(exc)) from exc
    if not isinstance(decoded, dict):
        raise ValueError("JSON root must be an object")
    return cast(dict[str, object], decoded)


def _mcp_servers(config: dict[str, object]) -> dict[str, object]:
    """Return a writable MCP server map, rejecting a conflicting user shape."""
    current = config.get("mcpServers")
    if current is None:
        servers: dict[str, object] = {}
        config["mcpServers"] = servers
        return servers
    if not isinstance(current, dict):
        raise ValueError("mcpServers must be an object")
    return cast(dict[str, object], current)


def _invalid(client: str, path: Path, error: ValueError) -> InstallRefused:
    return InstallRefused(f"Refusing to replace invalid {client} MCP config {path}: {error}")


def _load_existing(client: str, path: Path) -> dict[str, object]:
    if not path.exists():
        return {}
    try:
        return _load_mcp_config_object(path)
    except ValueError as e:
        raise _invalid(client, path, e) from e


def _servers_of(client: str, path: Path, data: dict[str, object]) -> dict[str, object]:
    try:
        return _mcp_servers(data)
    except ValueError as e:
        raise _invalid(client, path, e) from e


def _write_config(path: Path, data: dict[str, object]) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding=defaults.ENCODING)
    report_written(path)


def install_cursor_entry(path: Path, entry: dict[str, object], *, force: bool) -> None:
    data = _load_existing(CURSOR, path)
    if path.exists():
        has_existing = _servers_of(CURSOR, path, data).get(defaults.APP_NAME) is not None
        if has_existing and not force:
            raise InstallRefused(
                f"{path} already has an llm-wiki entry; rerun with --force to replace it."
            )
    _servers_of(CURSOR, path, data)[defaults.APP_NAME] = entry
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_config(path, data)


def install_claude_entry(path: Path, entry: dict[str, object]) -> None:
    data = _load_existing("Claude", path)
    _servers_of("Claude", path, data)[defaults.APP_NAME] = entry
    _write_config(path, data)

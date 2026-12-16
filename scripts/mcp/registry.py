"""MCP tool visibility rules shared by stdio and embedded transports."""

from __future__ import annotations

from typing import Any

from mcp.constants import FULL_MODE, READ_ONLY_MODE


def tools_mode(mcp: Any) -> str:
    """The normalised ``mcp.tools_mode`` setting."""
    return str(mcp.get("tools_mode") or FULL_MODE).strip().lower()


def build_active_tools(
    cfg: dict[str, Any],
    registry: dict[str, dict[str, Any]],
    read_only_names: frozenset[str],
) -> dict[str, dict[str, Any]]:
    """Filter tools according to MCP mode, explicit allowlists, and feature gates."""
    mcp = cfg.get("mcp") or {}
    out = dict(registry)
    from lib.config_loader import DEFAULTS

    gate_defaults = DEFAULTS.get("mcp") or {}
    for name, spec in list(out.items()):
        gate = spec.get("gate")
        if not gate:
            continue
        if not bool(mcp.get(gate, gate_defaults.get(gate, False))):
            out.pop(name, None)
    mode = tools_mode(mcp)
    allow = mcp.get("tools_allowlist") or []
    if not isinstance(allow, list):
        allow = []
    if mode == FULL_MODE:
        return out
    if mode == READ_ONLY_MODE:
        return {name: tool for name, tool in out.items() if name in read_only_names}
    if mode == "custom":
        allowed_names = read_only_names if not allow else frozenset(map(str, allow))
        return {name: tool for name, tool in out.items() if name in allowed_names}
    return out

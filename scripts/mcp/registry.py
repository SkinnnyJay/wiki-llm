"""MCP tool visibility rules shared by stdio and embedded transports."""

from __future__ import annotations

from typing import Any


def build_active_tools(
    cfg: dict[str, Any],
    registry: dict[str, dict[str, Any]],
    read_only_names: frozenset[str],
) -> dict[str, dict[str, Any]]:
    """Filter tools according to MCP mode, explicit allowlists, and feature gates."""
    mcp = cfg.get("mcp") or {}
    out = dict(registry)
    # Each tool names its own gate (TOOLS[...]["gate"]); defaults come from
    # config_loader so this file cannot disagree with the handlers. It previously
    # defaulted ingest_enabled to True while tools_write.py defaulted it to False,
    # so for any config not passed through config_loader (i.e. tests) wiki_ingest
    # was advertised in tools/list and always refused when called.
    from lib.config_loader import DEFAULTS

    gate_defaults = DEFAULTS.get("mcp") or {}
    for name, spec in list(out.items()):
        gate = spec.get("gate")
        if not gate:
            continue
        if not bool(mcp.get(gate, gate_defaults.get(gate, False))):
            out.pop(name, None)
    mode = str(mcp.get("tools_mode") or "full").strip().lower()
    allow = mcp.get("tools_allowlist") or []
    if not isinstance(allow, list):
        allow = []
    if mode == "full":
        return out
    if mode == "read_only":
        return {name: tool for name, tool in out.items() if name in read_only_names}
    if mode == "custom":
        allowed_names = read_only_names if not allow else frozenset(map(str, allow))
        return {name: tool for name, tool in out.items() if name in allowed_names}
    return out

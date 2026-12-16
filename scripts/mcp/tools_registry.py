"""MCP tool registry (schemas + handlers)."""

from __future__ import annotations

from typing import Any

from mcp.specs_content import CONTENT_TOOLS
from mcp.specs_graph import GRAPH_TOOLS
from mcp.specs_state import STATE_TOOLS
from mcp.specs_vault import VAULT_TOOLS

TOOLS: dict[str, dict[str, Any]] = {
    **VAULT_TOOLS,
    **GRAPH_TOOLS,
    **CONTENT_TOOLS,
    **STATE_TOOLS,
}

READ_ONLY_TOOL_NAMES: frozenset[str] = frozenset(
    name for name, spec in TOOLS.items() if not spec.get("mutates")
)

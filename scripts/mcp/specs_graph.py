"""Specs for the graph query, duplicate check and agent diary tools."""

from __future__ import annotations

from typing import Any

from mcp.schema import integer, object_schema, string, tool
from mcp.tools_kg import (
    tool_wiki_find_connections,
    tool_wiki_kg_query,
    tool_wiki_kg_stats,
    tool_wiki_kg_timeline,
    tool_wiki_kg_traverse,
)
from mcp.tools_read import tool_wiki_agent_diary_read, tool_wiki_check_duplicate
from mcp.tools_write import tool_wiki_agent_diary_append

GRAPH_TOOLS: dict[str, dict[str, Any]] = {
    "wiki_kg_query": tool(
        tool_wiki_kg_query,
        (
            "Query entity relationships from the knowledge graph. Returns current facts for "
            "an entity."
        ),
        object_schema(
            {
                "entity": string("Entity name to look up"),
                "as_of": string("Point-in-time filter (YYYY-MM-DD, optional)"),
            },
            ["entity"],
        ),
        mutates=False,
    ),
    "wiki_kg_timeline": tool(
        tool_wiki_kg_timeline,
        "Chronological history of an entity, or all facts if no entity given.",
        object_schema(
            {
                "entity": string("Entity (optional — omit for full timeline)"),
            }
        ),
        mutates=False,
    ),
    "wiki_kg_stats": tool(
        tool_wiki_kg_stats,
        "Knowledge graph overview: entity count, triple count, predicates.",
        object_schema(),
        mutates=False,
    ),
    "wiki_check_duplicate": tool(
        tool_wiki_check_duplicate,
        (
            "Content-hash duplicate check (same as ingest dedup). Pass raw markdown body or "
            "vault-relative path."
        ),
        object_schema(
            {
                "content": string("Raw markdown to hash (optional if path set)"),
                "path": string("Vault-relative path to a file to hash"),
            }
        ),
        mutates=False,
    ),
    "wiki_kg_traverse": tool(
        tool_wiki_kg_traverse,
        "BFS from an entity over active KG triples (undirected).",
        object_schema(
            {
                "start": string("Starting entity name"),
                "max_depth": integer("Hop depth (default 2)"),
            },
            ["start"],
        ),
        mutates=False,
    ),
    "wiki_find_connections": tool(
        tool_wiki_find_connections,
        "Shortest triple-path between two entities (tunnel / bridge discovery).",
        object_schema(
            {
                "entity_a": string(),
                "entity_b": string(),
                "max_depth": integer("Max triples on path (default 12)"),
            },
            ["entity_a", "entity_b"],
        ),
        mutates=False,
    ),
    "wiki_agent_diary_read": tool(
        tool_wiki_agent_diary_read,
        "Read per-agent diary (raw/agents/<id>/diary.md).",
        object_schema(
            {
                "agent_id": string(),
                "max_chars": integer("Truncate (0 = full)"),
            },
            ["agent_id"],
        ),
        mutates=False,
    ),
    "wiki_agent_diary_append": tool(
        tool_wiki_agent_diary_append,
        "Append a line to an agent diary (creates file if missing).",
        object_schema(
            {
                "agent_id": string(),
                "line": string("One log line (markdown bullet added)"),
                "source": string("Optional provenance label"),
            },
            ["agent_id", "line"],
        ),
        mutates=True,
    ),
}

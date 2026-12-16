"""Specs for the vault overview, page reading and search tools."""

from __future__ import annotations

from typing import Any

from ingest.constants import PATH_KEY, WIKI_DIR
from lib import choices, fields

from mcp.schema import enum_string, integer, object_schema, string, tool
from mcp.tools_read import (
    tool_wiki_doctor,
    tool_wiki_find_related,
    tool_wiki_git_status,
    tool_wiki_graph,
    tool_wiki_knowledge_test,
    tool_wiki_list_topics,
    tool_wiki_read_page,
    tool_wiki_search,
    tool_wiki_search_index_status,
    tool_wiki_status,
    tool_wiki_validate,
    tool_wiki_wake_up,
)

VAULT_TOOLS: dict[str, dict[str, Any]] = {
    "wiki_wake_up": tool(
        tool_wiki_wake_up,
        ("Load L0+L1 context blob — persona, topics, recent activity. Call this on session start."),
        object_schema(),
        mutates=False,
    ),
    "wiki_status": tool(
        tool_wiki_status,
        "Vault overview: file counts, config, backend modes.",
        object_schema(),
        mutates=False,
    ),
    "wiki_doctor": tool(
        tool_wiki_doctor,
        "Diagnose vault health (same report as `llm-wiki doctor`; does not apply fixes).",
        object_schema(),
        mutates=False,
    ),
    "wiki_list_topics": tool(
        tool_wiki_list_topics,
        "Tag index with wiki coverage markers.",
        object_schema(),
        mutates=False,
    ),
    "wiki_validate": tool(
        tool_wiki_validate,
        "Vault health check — returns issues (empty = healthy).",
        object_schema(),
        mutates=False,
    ),
    "wiki_knowledge_test": tool(
        tool_wiki_knowledge_test,
        (
            "Run knowledge regression tests (wiki path contains/absent). "
            "Default file: vault knowledge-tests.json or plugin examples/knowledge-tests.json."
        ),
        object_schema(
            {
                "file": string("Path to JSON tests file (optional)"),
            }
        ),
        mutates=False,
    ),
    "wiki_read_page": tool(
        tool_wiki_read_page,
        "Read markdown + frontmatter from a wiki/, raw/ or outputs/ file.",
        object_schema(
            {
                "path": string("Relative path within vault, e.g. wiki/auth.md"),
                "max_chars": integer(
                    "Truncate body (0 = use mcp.read_page_max_chars; both 0 = full file)"
                ),
            },
            [PATH_KEY],
        ),
        mutates=False,
    ),
    "wiki_graph": tool(
        tool_wiki_graph,
        "JSON graph of wiki pages: nodes and edges (wikilinks + md links).",
        object_schema(),
        mutates=False,
    ),
    "wiki_git_status": tool(
        tool_wiki_git_status,
        "Vault git state (short status).",
        object_schema(),
        mutates=False,
    ),
    "wiki_search": tool(
        tool_wiki_search,
        (
            "Search vault content. FTS5/BM25 by default, ChromaDB if configured. Returns "
            "ranked results with snippets."
        ),
        object_schema(
            {
                "query": string("Search query"),
                "limit": integer("Max results (default 5)"),
                "tag": string("Filter by tag (optional)"),
                "scope": enum_string(
                    ["all", WIKI_DIR, "raw", choices.MEMORY],
                    "wiki (default, compiled) | raw | memory | all",
                    default=WIKI_DIR,
                ),
                "wing": string(
                    "Optional palace-style scope: project/person (frontmatter wing / llm_wiki_wing)"
                ),
                "room": string("Optional topic scope (frontmatter room / llm_wiki_room)"),
            },
            [fields.QUERY],
        ),
        mutates=False,
    ),
    "wiki_find_related": tool(
        tool_wiki_find_related,
        "Find pages related to a given page (by title/tag similarity).",
        object_schema(
            {
                "page_path": string("Path to the page, e.g. wiki/auth.md"),
                "limit": integer("Max results (default 5)"),
            },
            ["page_path"],
        ),
        mutates=False,
    ),
    "wiki_search_index_status": tool(
        tool_wiki_search_index_status,
        "Search index stats: backend, file count, last indexed.",
        object_schema(),
        mutates=False,
    ),
}

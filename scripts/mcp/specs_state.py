"""Specs for the graph mutation, session memory and benchmark tools."""

from __future__ import annotations

from typing import Any

from lib import choices, fields

from mcp.constants import FTS5, SUITE_CONVOMEM, SUITE_LME, SUITE_LOCOMO, SUITE_LONGMEMEVAL
from mcp.schema import boolean, enum_string, integer, object_schema, string, string_list, tool
from mcp.tools_kg import tool_wiki_kg_add, tool_wiki_kg_invalidate, tool_wiki_kg_rebuild
from mcp.tools_read import tool_memory_list, tool_memory_recall, tool_memory_show
from mcp.tools_write import (
    tool_memory_log,
    tool_memory_prune,
    tool_memory_save,
    tool_wiki_benchmark_run,
)

STATE_TOOLS: dict[str, dict[str, Any]] = {
    "wiki_kg_add": tool(
        tool_wiki_kg_add,
        "Add a fact triple to the knowledge graph. E.g. ('team', 'decided_to_use', 'GraphQL').",
        object_schema(
            {
                "subject": string("Entity doing/being something"),
                "predicate": string("Relationship (e.g. 'uses', 'decided_to_use', 'assigned_to')"),
                "object_": string("Connected entity"),
                "valid_from": string("When this became true (YYYY-MM-DD, optional)"),
                "source": string("Source file path (optional)"),
            },
            [fields.SUBJECT, fields.PREDICATE, "object_"],
        ),
        mutates=True,
    ),
    "wiki_kg_invalidate": tool(
        tool_wiki_kg_invalidate,
        "Mark a fact as no longer true (set end date).",
        object_schema(
            {
                "subject": string("Entity"),
                "predicate": string("Relationship"),
                "object_": string("Connected entity"),
                "ended": string("When it stopped being true (YYYY-MM-DD, default: today)"),
            },
            [fields.SUBJECT, fields.PREDICATE, "object_"],
        ),
        mutates=True,
    ),
    "wiki_kg_rebuild": tool(
        tool_wiki_kg_rebuild,
        "Rebuild knowledge graph from vault files (extracts wikilinks + tags).",
        object_schema(),
        mutates=True,
    ),
    "memory_save": tool(
        tool_memory_save,
        "Update session memory (raw/memory/<id>.md). Prefer: llm-wiki memory save --current …",
        object_schema(
            {
                "session_id": string("Chat session id (omit if current=true)"),
                "current": boolean("Use .current-session in vault"),
                "summary": string("Agent notes section"),
                "compact_summary": string("Compact summary section"),
                "tags": string("Comma-separated tags"),
                "metadata": string("JSON object string (optional)"),
            }
        ),
        mutates=True,
    ),
    "memory_log": tool(
        tool_memory_log,
        "Append a conversation round to session memory. Prefer: llm-wiki memory log",
        object_schema(
            {
                "session_id": string("Chat session id (omit if current=true)"),
                "current": boolean("Use .current-session in vault"),
                "message_preview": string(
                    "Short preview of the conversation round (max 500 chars)"
                ),
            }
        ),
        mutates=True,
    ),
    "memory_list": tool(
        tool_memory_list,
        "List session memory files. Prefer: llm-wiki memory list",
        object_schema(
            {
                "session_id": string("Filter: id, glob, or comma list"),
                "tag": string("Filter by frontmatter tag"),
            }
        ),
        mutates=False,
    ),
    "memory_show": tool(
        tool_memory_show,
        "Read one session memory file. Prefer: llm-wiki memory show --current",
        object_schema(
            {
                "session_id": string(),
                "current": boolean(),
            }
        ),
        mutates=False,
    ),
    "memory_recall": tool(
        tool_memory_recall,
        "Search session memories (indexed). Prefer: llm-wiki memory recall …",
        object_schema(
            {
                "query": string(),
                "session_id": string("Scope to session(s)"),
                "tag": string(),
                "limit": integer(),
                "current": boolean("Scope to current session"),
            },
            [fields.QUERY],
        ),
        mutates=False,
    ),
    "memory_prune": tool(
        tool_memory_prune,
        "Delete session memory files. Prefer: llm-wiki memory prune …",
        object_schema(
            {
                "session_id": string(),
                "tag": string(),
                "older_than_days": integer(),
                "keep": integer(),
                "dry_run": boolean(),
            }
        ),
        mutates=True,
    ),
    "wiki_benchmark_run": tool(
        tool_wiki_benchmark_run,
        (
            "Run retrieval benchmark (LME / LoCoMo / ConvoMem) with vault config. CLI: "
            "llm-wiki benchmark run …"
        ),
        object_schema(
            {
                "suite": enum_string(
                    [SUITE_LME, SUITE_LONGMEMEVAL, SUITE_LOCOMO, SUITE_CONVOMEM],
                    "lme | locomo | convomem (aliases: longmemeval → lme)",
                ),
                "limit": integer("Max questions (0 = all)"),
                "backend": enum_string(
                    [FTS5, choices.GREP, choices.CHROMADB, choices.HYBRID],
                    "fts5 | grep | chromadb | hybrid",
                ),
                "compressor": enum_string(
                    ["raw", choices.STENO, choices.PRUNE, choices.EXTRACT, choices.COMPACT],
                    "raw | steno | prune | extract | compact",
                ),
                "use_llm": boolean(
                    "Set LLM_WIKI_BENCHMARK_LLM=1 for this run (rerank per "
                    "benchmark.search.rerank_llm)"
                ),
                "top_k": integer("Retrieval depth for LME (default 5)"),
                "data_path": string(
                    "Optional dataset path (must be under vault or benchmark cache dir)"
                ),
                "no_metrics": boolean(
                    "If true, disable auto_record_metrics for this run (CLI --no-metrics)"
                ),
                "peers": string_list(
                    "Optional peer ids (mem0, mempalace, claude-mem, supermemory) for "
                    "LME; same LongMemEval JSON as vault LME"
                ),
                "strict_peers": boolean(
                    "Fail if any peer cannot run (CLI --strict-peers / benchmark.peers.strict)"
                ),
            }
        ),
        mutates=True,
        gate="benchmark_tool_enabled",
    ),
}

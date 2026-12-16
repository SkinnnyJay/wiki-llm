"""Specs for the ingest, site, metrics, config and compile tools."""

from __future__ import annotations

from typing import Any

from ingest.constants import PATH_KEY
from lib import fields

from mcp.constants import COMPILE_GATE
from mcp.schema import boolean, integer, object_schema, string, tool
from mcp.tools_read import (
    tool_wiki_benchmark_suites,
    tool_wiki_metrics_query,
    tool_wiki_metrics_stats,
    tool_wiki_raw_validate,
)
from mcp.tools_write import (
    tool_wiki_build_site,
    tool_wiki_compile,
    tool_wiki_configure,
    tool_wiki_graph_build,
    tool_wiki_ingest,
    tool_wiki_lint,
    tool_wiki_reindex,
)

CONTENT_TOOLS: dict[str, dict[str, Any]] = {
    "wiki_ingest": tool(
        tool_wiki_ingest,
        (
            "Trigger an ingest adapter (url, file, pdf, youtube, etc.) and run post-ingest "
            "pipeline (CLI parity)."
        ),
        object_schema(
            {
                "adapter": string("Adapter name (url, file, pdf, youtube, brave, etc.)"),
                "source": string("Source URL or file path"),
                "tags": string("Comma-separated tags (optional)"),
                "out": string("Output path under raw/ (optional)"),
                "force": boolean(
                    "Bypass integration enable check and dedup/security gates where "
                    "applicable (matches CLI --force)"
                ),
                "force_security": boolean(
                    "Run security scan even when ingest security is disabled (CLI --force-security)"
                ),
            },
            ["adapter", fields.SOURCE],
        ),
        mutates=True,
        gate="ingest_enabled",
    ),
    "wiki_raw_validate": tool(
        tool_wiki_raw_validate,
        (
            "Validate a raw/ file for structural issues (optional autofix, same rules as CLI "
            "raw validate)."
        ),
        object_schema(
            {
                "path": string("Path under raw/, e.g. notes/auth.md"),
                "autofix": boolean("Apply safe deterministic fixes before validating"),
            },
            [PATH_KEY],
        ),
        mutates=False,
    ),
    "wiki_build_site": tool(
        tool_wiki_build_site,
        "Rebuild the static wiki viewer.",
        object_schema(
            {
                "if_stale": boolean(
                    "If true, skip build when viewer output is already up to date (CLI --if-stale)"
                ),
            }
        ),
        mutates=True,
    ),
    "wiki_metrics_stats": tool(
        tool_wiki_metrics_stats,
        "Metrics file summary (read-only). CLI: llm-wiki metrics stats",
        object_schema(),
        mutates=False,
    ),
    "wiki_metrics_query": tool(
        tool_wiki_metrics_query,
        "Query metrics JSONL records (read-only). CLI: llm-wiki metrics query",
        object_schema(
            {
                "key": string("Filter by metric key (optional)"),
                "since": string("ISO timestamp lower bound (optional)"),
                "limit": integer("Max records (default 100)"),
            }
        ),
        mutates=False,
    ),
    "wiki_benchmark_suites": tool(
        tool_wiki_benchmark_suites,
        "Print benchmark suite help text. CLI: llm-wiki benchmark suites",
        object_schema(),
        mutates=False,
        gate="benchmark_tool_enabled",
    ),
    "wiki_graph_build": tool(
        tool_wiki_graph_build,
        (
            "Build D3 link/knowledge graph bundle (HTML) under output dir. Distinct from "
            "wiki_graph JSON export."
        ),
        object_schema(
            {
                "mode": string("links | knowledge"),
                "out": string("Output directory (default: .tmp/llm-wiki-graph under the vault)"),
            }
        ),
        mutates=True,
    ),
    "wiki_configure": tool(
        tool_wiki_configure,
        "Update a config.json key. Dot-separated path, e.g. 'mcp.search_backend'.",
        object_schema(
            {
                "key": string("Config key path (dot-separated)"),
                "value": string("New value (JSON-parsed if valid, string otherwise)"),
            },
            ["key", fields.VALUE],
        ),
        mutates=True,
    ),
    "wiki_reindex": tool(
        tool_wiki_reindex,
        "Rebuild the search index from vault files.",
        object_schema(),
        mutates=True,
    ),
    "wiki_lint": tool(
        tool_wiki_lint,
        (
            "Deterministic wiki lint (orphans, links, schema/stale). "
            "Writes outputs/lint-report.json and claim IR when compile.extract_claims."
        ),
        object_schema(
            {
                "schema": boolean("Require provenance frontmatter (sources)"),
                "check_stale": boolean("Flag pages past stale_after (default true)"),
                "check_outputs": boolean("Flag outputs/ vs wiki name overlap (default true)"),
            }
        ),
        mutates=True,
        gate=COMPILE_GATE,
    ),
    "wiki_compile": tool(
        tool_wiki_compile,
        (
            "Knowledge CI: validate + lint/claims + KG rebuild/conflicts + optional site. "
            "Does not auto-write topic pages. Prefer after wiki-ingest merges."
        ),
        object_schema(
            {
                "schema": boolean("Strict provenance schema"),
                "no_kg": boolean("Skip KG rebuild/conflicts"),
                "no_site": boolean("Skip viewer rebuild"),
                "raw": string("Surgical: lint/claims for pages citing this raw/ path"),
                "stubs": boolean("Write draft claim stubs under outputs/stubs/ (never wiki/)"),
            }
        ),
        mutates=True,
        gate=COMPILE_GATE,
    ),
}

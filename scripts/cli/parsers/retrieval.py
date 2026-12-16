"""Argparse definitions for the retrieval commands."""

from __future__ import annotations

import argparse
from pathlib import Path

from cli.arguments import positive_int
from cli.core_commands import (
    cmd_graph,
    cmd_graph_knowledge,
    cmd_list_topics,
    cmd_research_loop_cli,
    cmd_search,
    cmd_wakeup,
)


def add_search(sub: argparse._SubParsersAction) -> None:
    psearch = sub.add_parser("search", help="Search vault content")
    psearch.add_argument("query")
    psearch.add_argument(
        "--limit",
        type=positive_int,
        default=5,
        help="Maximum results (default: 5; must be positive)",
    )
    psearch.add_argument("--tag", default="", help="Filter by tag")
    psearch.add_argument(
        "--scope",
        default="all",
        choices=["all", "wiki", "raw", "memory"],
        help="Content scope (default: all)",
    )
    psearch.set_defaults(func=cmd_search)


def add_research_loop(sub: argparse._SubParsersAction) -> None:
    prl = sub.add_parser(
        "research-loop",
        help="Run research tasks file (JSON default; YAML needs PyYAML; research_loop.enabled)",
    )
    prl.add_argument("--dry-run", action="store_true", help="List runnable tasks only")
    prl.add_argument("--task", metavar="ID", help="Run a single task by id")
    prl.add_argument("--force", action="store_true", help="Ignore integrations.<adapter>.enabled")
    prl.set_defaults(func=cmd_research_loop_cli)


def add_graph(sub: argparse._SubParsersAction) -> None:
    pgr = sub.add_parser(
        "graph",
        help="Generate D3 wiki link graph into .tmp/llm-wiki-graph (serve with http.server)",
    )
    pgr.add_argument(
        "--mode",
        choices=["links", "knowledge"],
        default="links",
        help="links: degree-colored; knowledge: connected-component clusters",
    )
    pgr.add_argument(
        "--out",
        type=Path,
        help="Output directory (default: <vault>/.tmp/llm-wiki-graph)",
    )
    pgr.set_defaults(func=cmd_graph)


def add_graph_knowledge(sub: argparse._SubParsersAction) -> None:
    pgk = sub.add_parser(
        "graph-knowledge",
        help="Alias for graph --mode knowledge (cluster pages that link into the same component)",
    )
    pgk.add_argument(
        "--out",
        type=Path,
        help="Output directory (default: <vault>/.tmp/llm-wiki-graph)",
    )
    pgk.set_defaults(func=cmd_graph_knowledge)


def add_wake_up(sub: argparse._SubParsersAction) -> None:
    pwakeup = sub.add_parser("wake-up", help="Print L0+L1 context blob")
    pwakeup.add_argument(
        "--update-claude",
        action="store_true",
        help="Refresh ## Memory Stack in llm-wiki/CLAUDE.md",
    )
    pwakeup.set_defaults(func=cmd_wakeup)


def add_list_topics(sub: argparse._SubParsersAction) -> None:
    pltopics = sub.add_parser("list-topics", help="Show tag index with wiki coverage")
    pltopics.set_defaults(func=cmd_list_topics)

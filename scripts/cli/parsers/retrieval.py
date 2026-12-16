"""Argparse definitions for the retrieval commands."""

from __future__ import annotations

import argparse
from pathlib import Path

from lib import choices

from cli import flags, keys, words
from cli.arguments import GRAPH_MODES, SEARCH_SCOPES, positive_int
from cli.core_commands import (
    cmd_graph,
    cmd_graph_knowledge,
    cmd_list_topics,
    cmd_research_loop_cli,
    cmd_search,
    cmd_wakeup,
)
from cli.parsers.options import add_switch


def add_search(sub: argparse._SubParsersAction) -> None:
    psearch = sub.add_parser(keys.SEARCH, help="Search vault content")
    psearch.add_argument(words.QUERY)
    psearch.add_argument(
        flags.LIMIT,
        type=positive_int,
        default=5,
        help="Maximum results (default: 5; must be positive)",
    )
    psearch.add_argument(flags.TAG, default="", help="Filter by tag")
    psearch.add_argument(
        "--scope",
        default="all",
        choices=list(SEARCH_SCOPES),
        help="Content scope (default: all)",
    )
    psearch.set_defaults(func=cmd_search)


def add_research_loop(sub: argparse._SubParsersAction) -> None:
    prl = sub.add_parser(
        "research-loop",
        help="Run research tasks file (JSON default; YAML needs PyYAML; research_loop.enabled)",
    )
    add_switch(prl, flags.DRY_RUN, help="List runnable tasks only")
    prl.add_argument("--task", metavar="ID", help="Run a single task by id")
    add_switch(prl, flags.FORCE, help="Ignore integrations.<adapter>.enabled")
    prl.set_defaults(func=cmd_research_loop_cli)


def add_graph(sub: argparse._SubParsersAction) -> None:
    pgr = sub.add_parser(
        keys.GRAPH,
        help="Generate D3 wiki link graph into .tmp/llm-wiki-graph (serve with http.server)",
    )
    pgr.add_argument(
        choices.FLAG_MODE,
        choices=list(GRAPH_MODES),
        default=words.LINKS,
        help="links: degree-colored; knowledge: connected-component clusters",
    )
    pgr.add_argument(
        flags.OUT,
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
        flags.OUT,
        type=Path,
        help="Output directory (default: <vault>/.tmp/llm-wiki-graph)",
    )
    pgk.set_defaults(func=cmd_graph_knowledge)


def add_wake_up(sub: argparse._SubParsersAction) -> None:
    pwakeup = sub.add_parser("wake-up", help="Print L0+L1 context blob")
    add_switch(pwakeup, "--update-claude", help="Refresh ## Memory Stack in llm-wiki/CLAUDE.md")
    pwakeup.set_defaults(func=cmd_wakeup)


def add_list_topics(sub: argparse._SubParsersAction) -> None:
    pltopics = sub.add_parser("list-topics", help="Show tag index with wiki coverage")
    pltopics.set_defaults(func=cmd_list_topics)

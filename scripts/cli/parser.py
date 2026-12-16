"""Argparse definition for the llm-wiki CLI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from lib.version import __version__

from cli import defaults, flags
from cli.parsers import (
    benchmark,
    kg,
    maintenance,
    mcp,
    memory,
    metrics,
    quality,
    raw,
    retrieval,
    sources,
    vault,
)

_REGISTRATIONS = (
    vault.add_configure,
    vault.add_setup,
    vault.add_teardown,
    vault.add_build_site,
    quality.add_validate,
    quality.add_lint,
    quality.add_diff,
    quality.add_compile,
    quality.add_knowledge_test,
    quality.add_doctor,
    retrieval.add_search,
    sources.add_ingest,
    sources.add_deps,
    sources.add_integrations,
    vault.add_git,
    retrieval.add_research_loop,
    retrieval.add_graph,
    retrieval.add_graph_knowledge,
    retrieval.add_wake_up,
    retrieval.add_list_topics,
    sources.add_security,
    raw.add_raw,
    maintenance.add_check,
    maintenance.add_sync_agent_docs,
    maintenance.add_smoke_test,
    maintenance.add_test_report,
    mcp.add_mcp,
    kg.add_kg,
    metrics.add_metrics,
    benchmark.add_benchmark,
    memory.add_memory,
)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=defaults.APP_NAME)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument(
        flags.VAULT,
        help="Path to vault directory (default: ./llm-wiki or LLM_WIKI_VAULT)",
    )

    sub = p.add_subparsers(dest="cmd", required=False)
    for register in _REGISTRATIONS:
        register(sub)
    return p

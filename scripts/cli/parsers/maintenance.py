"""Argparse definitions for the maintenance commands."""

from __future__ import annotations

import argparse

from lib.self_check import cmd_check, cmd_smoke_test
from lib.test_report import cmd_test_report
from lib.test_tiers import add_tier_flags

from cli import flags, words
from cli.core_commands import cmd_sync_agent_docs
from cli.parsers.options import add_switch


def add_check(sub: argparse._SubParsersAction) -> None:
    pch = sub.add_parser(
        words.CHECK,
        help="Fast vault/plugin sanity checks (config, optional compileall); hints for smoke-test",
    )
    add_switch(
        pch,
        "--plugin-repo",
        help="Plugin repo: verify agent docs match docs/AGENTS.shared.md + compileall scripts/",
    )
    add_switch(pch, "--claude-validate", help="If `claude` is on PATH, run: claude plugin validate")
    pch.set_defaults(func=cmd_check)


def add_sync_agent_docs(sub: argparse._SubParsersAction) -> None:
    psync = sub.add_parser(
        "sync-agent-docs",
        help="Regenerate AGENTS.md, CLAUDE.md, rules from docs/AGENTS.shared.md (plugin repo)",
    )
    add_switch(
        psync,
        "--check",
        help="Exit 1 if generated files differ from docs/AGENTS.shared.md (does not write)",
    )
    psync.set_defaults(func=cmd_sync_agent_docs)


def add_smoke_test(sub: argparse._SubParsersAction) -> None:
    pst = sub.add_parser(
        "smoke-test",
        help=(
            "Run full pytest suite (contracts, CLI help, vault flow, E2E, hooks, MCP stdio, "
            "golden replay, adapters) from plugin root"
        ),
    )
    add_switch(pst, "-v", "--verbose", help="pytest -v")
    add_tier_flags(pst)
    add_switch(pst, "--only-contracts", help="Run only tests/plugin_contracts.test.py")
    add_switch(
        pst, "--replay", help="Run only golden replay tests (tests marked @pytest.mark.replay)"
    )
    pst.add_argument(
        "pytest_args",
        nargs=argparse.REMAINDER,
        help="Extra args passed to pytest (use -- before them)",
    )
    pst.set_defaults(func=cmd_smoke_test)


def add_test_report(sub: argparse._SubParsersAction) -> None:
    ptr = sub.add_parser(
        "test-report",
        help=(
            "Run executable CLI/doc checks and print a PASS/FAIL table (skills: frontmatter "
            "only; no LLM)"
        ),
    )
    add_switch(
        ptr,
        "--network",
        help="Run harvested network-requiring llm-wiki lines and probe https://example.com",
    )
    ptr.add_argument(
        flags.JSON,
        metavar="FILE",
        help="Write machine-readable report (JSON) to FILE",
    )
    add_switch(ptr, "--plain", help="Plain text output instead of Markdown")
    ptr.set_defaults(func=cmd_test_report)

"""Argparse definitions for the sources commands."""

from __future__ import annotations

import argparse

from cli.core_commands import cmd_deps, cmd_ingest, cmd_integrations, cmd_security


def add_ingest(sub: argparse._SubParsersAction) -> None:
    pi = sub.add_parser("ingest", help="Ingest via adapter")
    pi.add_argument("--list", action="store_true")
    pi.add_argument("--force", action="store_true", help="Ignore integrations.<id>.enabled")
    pi.add_argument("--force-security", action="store_true", help="Scan even if security disabled")
    pi.add_argument("--tags", default="", help="Comma-separated manual tags (e.g. auth,billing)")
    pi.add_argument("adapter_args", nargs=argparse.REMAINDER)
    pi.set_defaults(func=cmd_ingest)


def add_deps(sub: argparse._SubParsersAction) -> None:
    pdeps = sub.add_parser("deps", help="Check optional pip deps (e.g. PDF ingest)")
    pdeps.add_argument(
        "deps_cmd",
        nargs="?",
        default="check",
        choices=["check"],
        help="check: verify pdf2image/anthropic for PDF Vision ingest (default)",
    )
    pdeps.set_defaults(func=cmd_deps)


def add_integrations(sub: argparse._SubParsersAction) -> None:
    pint = sub.add_parser("integrations", help="integrations status|validate|wizard|set-key")
    int_sub = pint.add_subparsers(dest="integrations_cmd")
    int_sub.add_parser("status", help="Show each adapter's readiness")
    int_sub.add_parser("validate", help="Exit non-zero if any adapter is misconfigured")
    int_sub.add_parser("wizard", help="Interactive setup for all integrations")
    psk = int_sub.add_parser(
        "set-key",
        help="Set an API key for an adapter (saved to ~/.claude/settings.json)",
    )
    psk.add_argument("adapter", help="Adapter id (e.g. firecrawl, perplexity, twitter)")
    psk.add_argument("key_value", help="The API key value to store")
    pint.set_defaults(func=cmd_integrations, integrations_cmd="status")


def add_security(sub: argparse._SubParsersAction) -> None:
    psec = sub.add_parser("security", help="Security scan")
    psec_sub = psec.add_subparsers(dest="sec_cmd", required=True)
    pscan = psec_sub.add_parser("scan")
    pscan.add_argument("file")
    pscan.set_defaults(func=cmd_security)

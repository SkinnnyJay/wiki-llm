"""Argparse definitions for the sources commands."""

from __future__ import annotations

import argparse

from cli import flags, keys, words
from cli.core_commands import cmd_deps, cmd_ingest, cmd_integrations, cmd_security
from cli.parsers.options import add_switch


def add_ingest(sub: argparse._SubParsersAction) -> None:
    pi = sub.add_parser("ingest", help="Ingest via adapter")
    add_switch(pi, "--list")
    add_switch(pi, flags.FORCE, help="Ignore integrations.<id>.enabled")
    add_switch(pi, "--force-security", help="Scan even if security disabled")
    pi.add_argument(flags.TAGS, default="", help="Comma-separated manual tags (e.g. auth,billing)")
    pi.add_argument("adapter_args", nargs=argparse.REMAINDER)
    pi.set_defaults(func=cmd_ingest)


def add_deps(sub: argparse._SubParsersAction) -> None:
    pdeps = sub.add_parser("deps", help="Check optional pip deps (e.g. PDF ingest)")
    pdeps.add_argument(
        "deps_cmd",
        nargs="?",
        default=words.CHECK,
        choices=[words.CHECK],
        help="check: verify pdf2image/anthropic for PDF Vision ingest (default)",
    )
    pdeps.set_defaults(func=cmd_deps)


def add_integrations(sub: argparse._SubParsersAction) -> None:
    pint = sub.add_parser(keys.INTEGRATIONS, help="integrations status|validate|wizard|set-key")
    int_sub = pint.add_subparsers(dest="integrations_cmd")
    int_sub.add_parser(words.STATUS, help="Show each adapter's readiness")
    int_sub.add_parser(words.VALIDATE, help="Exit non-zero if any adapter is misconfigured")
    int_sub.add_parser(words.WIZARD, help="Interactive setup for all integrations")
    psk = int_sub.add_parser(
        words.SET_KEY,
        help="Set an API key for an adapter (saved to ~/.claude/settings.json)",
    )
    psk.add_argument(keys.ADAPTER, help="Adapter id (e.g. firecrawl, perplexity, twitter)")
    psk.add_argument(keys.KEY_VALUE, help="The API key value to store")
    pint.set_defaults(func=cmd_integrations, integrations_cmd=words.STATUS)


def add_security(sub: argparse._SubParsersAction) -> None:
    psec = sub.add_parser("security", help="Security scan")
    psec_sub = psec.add_subparsers(dest="sec_cmd", required=True)
    pscan = psec_sub.add_parser("scan")
    pscan.add_argument(keys.FILE)
    pscan.set_defaults(func=cmd_security)

"""Argparse definitions for the quality commands."""

from __future__ import annotations

import argparse

from cli.core_commands import cmd_compile, cmd_diff, cmd_knowledge_test, cmd_lint, cmd_validate
from cli.doctor_commands import cmd_doctor


def add_validate(sub: argparse._SubParsersAction) -> None:
    pv = sub.add_parser("validate", help="Check vault layout")
    pv.add_argument(
        "--wikilinks",
        action="store_true",
        help="Fail if wikilinks point to missing wiki pages",
    )
    pv.add_argument(
        "--schema",
        action="store_true",
        help="Enforce wiki frontmatter provenance schema (sources/confidence/…)",
    )
    pv.set_defaults(func=cmd_validate)


def add_lint(sub: argparse._SubParsersAction) -> None:
    plint = sub.add_parser("lint", help="Deterministic wiki health (orphans, links, schema, stale)")
    plint.add_argument("--schema", action="store_true", help="Require provenance frontmatter")
    plint.add_argument("--no-stale", action="store_true", help="Skip stale_after checks")
    plint.add_argument("--no-outputs", action="store_true", help="Skip outputs/ vs wiki overlap")
    plint.add_argument("--json", dest="json_out", action="store_true", help="JSON report")
    plint.add_argument(
        "--write-report",
        action="store_true",
        help="Write outputs/lint-report.json",
    )
    plint.set_defaults(func=cmd_lint)


def add_diff(sub: argparse._SubParsersAction) -> None:
    pdiff = sub.add_parser("diff", help="Knowledge diff: wiki/.kg changes since a git ref")
    pdiff.add_argument("--since", default="HEAD~1", help="Git ref (default: HEAD~1)")
    pdiff.add_argument("--json", dest="json_out", action="store_true")
    pdiff.add_argument(
        "--write-report", action="store_true", help="Write outputs/knowledge-diff.json"
    )
    pdiff.set_defaults(func=cmd_diff)


def add_compile(sub: argparse._SubParsersAction) -> None:
    pcomp = sub.add_parser(
        "compile",
        help="Run knowledge CI gates (validate+lint+KG conflicts+optional site)",
    )
    pcomp.add_argument("--schema", action="store_true", help="Strict provenance schema")
    pcomp.add_argument("--no-kg", action="store_true", help="Skip KG rebuild/conflicts")
    pcomp.add_argument("--no-site", action="store_true", help="Skip viewer rebuild")
    pcomp.add_argument(
        "--raw",
        default="",
        help="Surgical recompile: lint/claims for wiki pages citing this raw/ path",
    )
    pcomp.add_argument(
        "--stubs",
        action="store_true",
        help="Write draft claim stubs under outputs/stubs/ (never wiki/)",
    )
    pcomp.add_argument("--json", dest="json_out", action="store_true")
    pcomp.set_defaults(func=cmd_compile)


def add_knowledge_test(sub: argparse._SubParsersAction) -> None:
    pkt = sub.add_parser(
        "knowledge-test",
        help="Run knowledge regression tests (wiki claim contains/absent)",
    )
    pkt.add_argument(
        "--file",
        default="",
        help="JSON tests file (default: vault knowledge-tests.json or examples/)",
    )
    pkt.add_argument("--json", dest="json_out", action="store_true")
    pkt.set_defaults(func=cmd_knowledge_test)


def add_doctor(sub: argparse._SubParsersAction) -> None:
    pdoctor = sub.add_parser(
        "doctor", help="Diagnose vault health; --fix applies safe repairs only"
    )
    pdoctor.add_argument(
        "--fix",
        action="store_true",
        help=(
            "Create missing vault/raw/wiki directories, add missing config defaults, and "
            "repair safe blank values"
        ),
    )
    pdoctor.set_defaults(func=cmd_doctor)

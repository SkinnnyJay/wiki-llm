"""Argparse definitions for the quality commands."""

from __future__ import annotations

import argparse

from cli import defaults, flags, keys, words
from cli.core_commands import cmd_compile, cmd_diff, cmd_knowledge_test, cmd_lint, cmd_validate
from cli.doctor_commands import cmd_doctor
from cli.parsers.options import add_json_switch, add_switch


def add_validate(sub: argparse._SubParsersAction) -> None:
    pv = sub.add_parser(words.VALIDATE, help="Check vault layout")
    add_switch(pv, "--wikilinks", help="Fail if wikilinks point to missing wiki pages")
    add_switch(
        pv, flags.SCHEMA, help="Enforce wiki frontmatter provenance schema (sources/confidence/…)"
    )
    pv.set_defaults(func=cmd_validate)


def add_lint(sub: argparse._SubParsersAction) -> None:
    plint = sub.add_parser("lint", help="Deterministic wiki health (orphans, links, schema, stale)")
    add_switch(plint, flags.SCHEMA, help="Require provenance frontmatter")
    add_switch(plint, "--no-stale", help="Skip stale_after checks")
    add_switch(plint, "--no-outputs", help="Skip outputs/ vs wiki overlap")
    add_json_switch(plint, help="JSON report")
    add_switch(plint, "--write-report", help="Write outputs/lint-report.json")
    plint.set_defaults(func=cmd_lint)


def add_diff(sub: argparse._SubParsersAction) -> None:
    pdiff = sub.add_parser(words.DIFF, help="Knowledge diff: wiki/.kg changes since a git ref")
    pdiff.add_argument(
        flags.SINCE, default=defaults.DEFAULT_DIFF_REF, help="Git ref (default: HEAD~1)"
    )
    add_json_switch(pdiff)
    add_switch(pdiff, "--write-report", help="Write outputs/knowledge-diff.json")
    pdiff.set_defaults(func=cmd_diff)


def add_compile(sub: argparse._SubParsersAction) -> None:
    pcomp = sub.add_parser(
        keys.COMPILE,
        help="Run knowledge CI gates (validate+lint+KG conflicts+optional site)",
    )
    add_switch(pcomp, flags.SCHEMA, help="Strict provenance schema")
    add_switch(pcomp, "--no-kg", help="Skip KG rebuild/conflicts")
    add_switch(pcomp, "--no-site", help="Skip viewer rebuild")
    pcomp.add_argument(
        "--raw",
        default="",
        help="Surgical recompile: lint/claims for wiki pages citing this raw/ path",
    )
    add_switch(pcomp, "--stubs", help="Write draft claim stubs under outputs/stubs/ (never wiki/)")
    add_json_switch(pcomp)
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
    add_json_switch(pkt)
    pkt.set_defaults(func=cmd_knowledge_test)


def add_doctor(sub: argparse._SubParsersAction) -> None:
    pdoctor = sub.add_parser(
        "doctor", help="Diagnose vault health; --fix applies safe repairs only"
    )
    add_switch(
        pdoctor,
        "--fix",
        help=(
            "Create missing vault/raw/wiki directories, add missing config defaults, and "
            "repair safe blank values"
        ),
    )
    pdoctor.set_defaults(func=cmd_doctor)

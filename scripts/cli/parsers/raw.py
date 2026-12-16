"""Argparse definitions for the raw commands."""

from __future__ import annotations

import argparse

from cli.core_commands import (
    cmd_raw_finish,
    cmd_raw_rebuild_index,
    cmd_raw_record,
    cmd_raw_validate,
)


def add_raw(sub: argparse._SubParsersAction) -> None:
    praw = sub.add_parser(
        "raw",
        help="Validate markdown under raw/ (deterministic) + append preparation audit log",
    )
    praw_sub = praw.add_subparsers(dest="raw_cmd", required=True)
    _add_validate(praw_sub)
    _add_record(praw_sub)
    _add_finish(praw_sub)
    _add_rebuild_index(praw_sub)


def _add_validate(praw_sub: argparse._SubParsersAction) -> None:
    praw_val = praw_sub.add_parser(
        "validate",
        help="Check structural markdown issues for a file under raw/ (exit 1 if problems)",
    )
    praw_val.add_argument(
        "path",
        help="Path relative to raw/, e.g. pdfs/issue.md",
    )
    praw_val.add_argument(
        "--autofix",
        action="store_true",
        help="Apply safe deterministic fixes (line endings, trailing whitespace, final newline)",
    )
    praw_val.set_defaults(func=cmd_raw_validate)


def _add_record(praw_sub: argparse._SubParsersAction) -> None:
    praw_rec = praw_sub.add_parser(
        "record",
        help="Append one JSON line to raw/.preparation-log.jsonl (audit trail after LLM cleanup)",
    )
    praw_rec.add_argument("path", help="Path relative to raw/, e.g. pdfs/issue.md")
    praw_rec.add_argument("--goal", required=True, help="What this preparation achieved")
    praw_rec.add_argument(
        "--action",
        default="noted",
        choices=["validated", "autofixed", "llm_cleaned", "noted"],
        help="Kind of preparation step",
    )
    praw_rec.add_argument("--notes", default="", help="Optional extra context")
    praw_rec.set_defaults(func=cmd_raw_record)


def _add_finish(praw_sub: argparse._SubParsersAction) -> None:
    praw_fin = praw_sub.add_parser(
        "finish",
        help=(
            "Autofix + validate, append preparation log, git commit with [prepare] (requires "
            "git.enabled)"
        ),
    )
    praw_fin.add_argument("path", help="Path relative to raw/, e.g. pdfs/issue.md")
    praw_fin.add_argument(
        "-m",
        "--message",
        required=True,
        help="Commit description (subject after [prepare]) and default preparation goal",
    )
    praw_fin.add_argument(
        "--goal",
        help="Override goal in raw/.preparation-log.jsonl (default: same as -m)",
    )
    praw_fin.add_argument(
        "--record-action",
        dest="record_action",
        default=None,
        choices=["validated", "autofixed", "llm_cleaned", "noted"],
        help="Log action (default: autofixed if autofix changed file, else validated)",
    )
    praw_fin.add_argument("--notes", default="", help="Optional notes in preparation log")
    praw_fin.add_argument(
        "--no-autofix",
        dest="autofix",
        action="store_false",
        help="Validate only (no deterministic autofix)",
    )
    praw_fin.add_argument(
        "--skip-git",
        action="store_true",
        help="Append preparation log only; do not commit",
    )
    praw_fin.set_defaults(func=cmd_raw_finish, autofix=True)


def _add_rebuild_index(praw_sub: argparse._SubParsersAction) -> None:
    praw_rebuild = praw_sub.add_parser(
        "rebuild-index",
        help="Rebuild .hashes.json and .tags.json from raw/ frontmatter",
    )
    praw_rebuild.set_defaults(func=cmd_raw_rebuild_index)

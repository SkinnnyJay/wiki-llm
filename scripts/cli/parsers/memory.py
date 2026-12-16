"""Argparse definitions for the memory commands."""

from __future__ import annotations

import argparse

from cli.arguments import nonnegative_int, positive_int
from cli.ops_commands import cmd_memory


def add_memory(sub: argparse._SubParsersAction) -> None:
    pmemory = sub.add_parser("memory", help="Session memory files under raw/memory/")
    pmemory_sub = pmemory.add_subparsers(dest="memory_sub", required=True)
    _add_save_and_log(pmemory_sub)
    _add_list_show_recall(pmemory_sub)
    _add_prune(pmemory_sub)
    pmemory.set_defaults(func=cmd_memory)


def _add_save_and_log(pmemory_sub: argparse._SubParsersAction) -> None:
    msave = pmemory_sub.add_parser("save", help="Update session memory markdown")
    msave.add_argument("--session-id", "-s", dest="session_id", default=None)
    msave.add_argument("-c", "--current", action="store_true")
    msave.add_argument("--summary", default=None)
    msave.add_argument("--compact-summary", default=None)
    msave.add_argument("--tags", default=None)
    msave.add_argument("--metadata", default=None)

    mlog = pmemory_sub.add_parser("log", help="Append a round entry (typically from Stop hook)")
    mlog.add_argument("--session-id", "-s", dest="session_id", default=None)
    mlog.add_argument("-c", "--current", action="store_true")
    mlog.add_argument(
        "--message-preview",
        default=None,
        help="Inline preview (avoid for multiline; use --message-preview-file from hooks)",
    )
    mlog.add_argument(
        "--message-preview-file",
        metavar="PATH",
        default=None,
        help="Read preview from file (UTF-8); preferred from shell hooks — avoids quoting bugs",
    )


def _add_list_show_recall(pmemory_sub: argparse._SubParsersAction) -> None:
    mlist = pmemory_sub.add_parser("list", help="List session memory files")
    mlist.add_argument("--session-id", dest="session_filter", default=None)
    mlist.add_argument("--tag", default=None)
    mlist.add_argument("--json", dest="json_out", action="store_true")

    mshow = pmemory_sub.add_parser("show", help="Print one session memory file")
    mshow.add_argument("session_id_arg", nargs="?", default=None)
    mshow.add_argument("-c", "--current", action="store_true")
    mshow.add_argument("--json", dest="json_out", action="store_true", help="Output as JSON")

    mrec = pmemory_sub.add_parser("recall", help="Search session memories (indexed scope memory)")
    mrec.add_argument("query")
    mrec.add_argument("--session-id", dest="session_filter", default=None)
    mrec.add_argument("-c", "--current", action="store_true")
    mrec.add_argument("--tag", default=None)
    mrec.add_argument("--limit", type=positive_int, default=5)
    mrec.add_argument("--json", dest="json_out", action="store_true", help="Output as JSON")


def _add_prune(pmemory_sub: argparse._SubParsersAction) -> None:
    mprune = pmemory_sub.add_parser("prune", help="Delete session memory files")
    mprune.add_argument("--session-id", dest="session_filter", default=None)
    mprune.add_argument("--tag", default=None)
    mprune.add_argument("--older-than", type=positive_int, dest="older_than", default=None)
    mprune.add_argument("--keep", type=nonnegative_int, default=None)
    mprune.add_argument("--dry-run", action="store_true")

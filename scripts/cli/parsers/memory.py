"""Argparse definitions for the memory commands."""

from __future__ import annotations

import argparse

from cli import flags, keys, words
from cli.arguments import nonnegative_int, positive_int
from cli.ops_commands import cmd_memory
from cli.parsers.options import add_json_output_switch, add_json_switch, add_switch


def add_memory(sub: argparse._SubParsersAction) -> None:
    pmemory = sub.add_parser(words.MEMORY, help="Session memory files under raw/memory/")
    pmemory_sub = pmemory.add_subparsers(dest="memory_sub", required=True)
    _add_save_and_log(pmemory_sub)
    _add_list_show_recall(pmemory_sub)
    _add_prune(pmemory_sub)
    pmemory.set_defaults(func=cmd_memory)


def _add_save_and_log(pmemory_sub: argparse._SubParsersAction) -> None:
    msave = pmemory_sub.add_parser(words.SAVE, help="Update session memory markdown")
    _add_session_id(msave, "-s", dest=keys.SESSION_ID)
    _add_current(msave)
    msave.add_argument("--summary", default=None)
    msave.add_argument("--compact-summary", default=None)
    msave.add_argument(flags.TAGS, default=None)
    msave.add_argument("--metadata", default=None)

    mlog = pmemory_sub.add_parser(words.LOG, help="Append a round entry (typically from Stop hook)")
    _add_session_id(mlog, "-s", dest=keys.SESSION_ID)
    _add_current(mlog)
    mlog.add_argument(
        "--message-preview",
        default=None,
        help="Inline preview (avoid for multiline; use --message-preview-file from hooks)",
    )
    mlog.add_argument(
        "--message-preview-file",
        metavar=flags.PATH_METAVAR,
        default=None,
        help="Read preview from file (UTF-8); preferred from shell hooks — avoids quoting bugs",
    )


def _add_list_show_recall(pmemory_sub: argparse._SubParsersAction) -> None:
    mlist = pmemory_sub.add_parser(words.LIST, help="List session memory files")
    _add_session_id(mlist, dest=keys.SESSION_FILTER)
    _add_tag_filter(mlist)
    add_json_switch(mlist)

    mshow = pmemory_sub.add_parser(words.SHOW, help="Print one session memory file")
    mshow.add_argument("session_id_arg", nargs="?", default=None)
    _add_current(mshow)
    add_json_output_switch(mshow)

    mrec = pmemory_sub.add_parser(
        words.RECALL, help="Search session memories (indexed scope memory)"
    )
    mrec.add_argument(words.QUERY)
    _add_session_id(mrec, dest=keys.SESSION_FILTER)
    _add_current(mrec)
    _add_tag_filter(mrec)
    mrec.add_argument(flags.LIMIT, type=positive_int, default=5)
    add_json_output_switch(mrec)


def _add_prune(pmemory_sub: argparse._SubParsersAction) -> None:
    mprune = pmemory_sub.add_parser(words.PRUNE, help="Delete session memory files")
    _add_session_id(mprune, dest=keys.SESSION_FILTER)
    _add_tag_filter(mprune)
    mprune.add_argument("--older-than", type=positive_int, dest="older_than", default=None)
    mprune.add_argument("--keep", type=nonnegative_int, default=None)
    add_switch(mprune, flags.DRY_RUN)


def _add_session_id(parser: argparse.ArgumentParser, *short: str, dest: str) -> None:
    parser.add_argument(flags.SESSION_ID, *short, dest=dest, default=None)


def _add_current(parser: argparse.ArgumentParser) -> None:
    add_switch(parser, "-c", flags.CURRENT)


def _add_tag_filter(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(flags.TAG, default=None)

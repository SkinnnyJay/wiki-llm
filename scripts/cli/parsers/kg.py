"""Argparse definitions for the kg commands."""

from __future__ import annotations

import argparse

from cli import keys, words
from cli.ops_commands import cmd_kg
from cli.parsers.options import add_json_output_switch, add_json_switch


def add_kg(sub: argparse._SubParsersAction) -> None:
    pkg = sub.add_parser(
        "kg",
        help="Knowledge graph: add/query/invalidate/timeline/stats/rebuild/conflicts",
    )
    pkg_sub = pkg.add_subparsers(dest="kg_sub", required=True)

    pkg_add = pkg_sub.add_parser(words.ADD, help="Add a fact triple")
    pkg_add.add_argument(keys.SUBJECT)
    pkg_add.add_argument(keys.PREDICATE)
    pkg_add.add_argument(keys.OBJECT)
    pkg_add.add_argument("--from", dest=keys.VALID_FROM, help="When this became true (YYYY-MM-DD)")
    pkg_add.add_argument("--source", help="Source file path")

    pkg_query = pkg_sub.add_parser(words.QUERY, help="Look up an entity")
    pkg_query.add_argument(keys.ENTITY)
    pkg_query.add_argument("--as-of", dest="as_of", help="Point-in-time filter (YYYY-MM-DD)")
    add_json_output_switch(pkg_query)

    pkg_inv = pkg_sub.add_parser(words.INVALIDATE, help="Mark a fact as ended")
    pkg_inv.add_argument(keys.SUBJECT)
    pkg_inv.add_argument(keys.PREDICATE)
    pkg_inv.add_argument(keys.OBJECT)
    pkg_inv.add_argument("--ended", help="When it stopped being true (YYYY-MM-DD, default: today)")

    pkg_tl = pkg_sub.add_parser(words.TIMELINE, help="Chronological entity history")
    pkg_tl.add_argument(keys.ENTITY, nargs="?", default=None)

    pkg_stats = pkg_sub.add_parser(words.STATS, help="Knowledge graph overview")
    add_json_output_switch(pkg_stats)
    pkg_sub.add_parser(words.REBUILD, help="Rebuild KG from vault wikilinks + tags")
    pkg_conf = pkg_sub.add_parser(
        words.CONFLICTS,
        help="List active (subject,predicate) pairs with multiple objects",
    )
    add_json_switch(pkg_conf)
    pkg.set_defaults(func=cmd_kg)

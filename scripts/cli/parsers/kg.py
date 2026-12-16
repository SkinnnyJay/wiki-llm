"""Argparse definitions for the kg commands."""

from __future__ import annotations

import argparse

from cli.ops_commands import cmd_kg


def add_kg(sub: argparse._SubParsersAction) -> None:
    pkg = sub.add_parser(
        "kg",
        help="Knowledge graph: add/query/invalidate/timeline/stats/rebuild/conflicts",
    )
    pkg_sub = pkg.add_subparsers(dest="kg_sub", required=True)

    pkg_add = pkg_sub.add_parser("add", help="Add a fact triple")
    pkg_add.add_argument("subject")
    pkg_add.add_argument("predicate")
    pkg_add.add_argument("object")
    pkg_add.add_argument("--from", dest="valid_from", help="When this became true (YYYY-MM-DD)")
    pkg_add.add_argument("--source", help="Source file path")

    pkg_query = pkg_sub.add_parser("query", help="Look up an entity")
    pkg_query.add_argument("entity")
    pkg_query.add_argument("--as-of", dest="as_of", help="Point-in-time filter (YYYY-MM-DD)")
    pkg_query.add_argument("--json", dest="json_out", action="store_true", help="Output as JSON")

    pkg_inv = pkg_sub.add_parser("invalidate", help="Mark a fact as ended")
    pkg_inv.add_argument("subject")
    pkg_inv.add_argument("predicate")
    pkg_inv.add_argument("object")
    pkg_inv.add_argument("--ended", help="When it stopped being true (YYYY-MM-DD, default: today)")

    pkg_tl = pkg_sub.add_parser("timeline", help="Chronological entity history")
    pkg_tl.add_argument("entity", nargs="?", default=None)

    pkg_stats = pkg_sub.add_parser("stats", help="Knowledge graph overview")
    pkg_stats.add_argument("--json", dest="json_out", action="store_true", help="Output as JSON")
    pkg_sub.add_parser("rebuild", help="Rebuild KG from vault wikilinks + tags")
    pkg_conf = pkg_sub.add_parser(
        "conflicts",
        help="List active (subject,predicate) pairs with multiple objects",
    )
    pkg_conf.add_argument("--json", dest="json_out", action="store_true")
    pkg.set_defaults(func=cmd_kg)

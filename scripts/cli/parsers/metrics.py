"""Argparse definitions for the metrics commands."""

from __future__ import annotations

import argparse

from lib import choices

from cli import flags, keys, words
from cli.arguments import positive_int
from cli.ops_commands import cmd_metrics
from cli.parsers.options import add_json_output_switch, add_switch


def add_metrics(sub: argparse._SubParsersAction) -> None:
    pmet = sub.add_parser(
        choices.METRICS,
        help="Operational metrics: record/query/stats/clear/report/summary (.metrics.jsonl)",
    )
    pmet_sub = pmet.add_subparsers(dest="metrics_sub", required=True)
    _add_record_and_query(pmet_sub)
    _add_stats_and_clear(pmet_sub)
    _add_report(pmet_sub)
    _add_summary(pmet_sub)
    pmet.set_defaults(func=cmd_metrics)


def _add_record_and_query(pmet_sub: argparse._SubParsersAction) -> None:
    pmet_rec = pmet_sub.add_parser(words.RECORD, help="Write one metric entry")
    pmet_rec.add_argument("key", help="Metric key (e.g. search.query_ms)")
    pmet_rec.add_argument(keys.VALUE, help="Metric value (number or string)")
    pmet_rec.add_argument("--meta", default=None, help='JSON metadata, e.g. \'{"query":"auth"}\'')
    pmet_rec.add_argument(flags.TAGS, default="", help="Comma-separated tags")

    pmet_query = pmet_sub.add_parser(words.QUERY, help="Read/filter metric records")
    _add_key_filter(pmet_query)
    pmet_query.add_argument(flags.SINCE, default=None, help="Filter records after this ISO date")
    pmet_query.add_argument(
        flags.LIMIT,
        type=positive_int,
        default=100,
        help="Max records to return (default 100)",
    )
    add_json_output_switch(pmet_query, dest="metrics_json")


def _add_stats_and_clear(pmet_sub: argparse._SubParsersAction) -> None:
    pmet_sub.add_parser(words.STATS, help="Summary: keys, counts, file size, date range")

    pmet_clear = pmet_sub.add_parser(words.CLEAR, help="Truncate or prune old entries")
    pmet_clear.add_argument(
        "--before",
        default=None,
        help="Remove entries before this ISO date (omit to clear all)",
    )
    add_switch(pmet_clear, "--yes", help="Confirm clear")


def _add_report(pmet_sub: argparse._SubParsersAction) -> None:
    pmet_report = pmet_sub.add_parser(words.REPORT, help="Generate Chart.js HTML metrics dashboard")
    pmet_report.add_argument(
        flags.SINCE,
        dest="metrics_report_since",
        default=None,
        help="Filter records after this ISO date/time (default: last 30 days)",
    )
    _add_key_filter(pmet_report, dest="metrics_report_key")
    pmet_report.add_argument(
        flags.OUT,
        dest="metrics_report_out",
        default=None,
        help="Output directory (default: .tmp/llm-wiki-metrics under cwd)",
    )


def _add_summary(pmet_sub: argparse._SubParsersAction) -> None:
    pmet_summary = pmet_sub.add_parser(
        words.SUMMARY, help="Print metrics summary table for chat/terminal"
    )
    pmet_summary.add_argument(
        flags.SINCE,
        dest="metrics_summary_since",
        default=None,
        help="Filter records after this ISO date/time (default: last 30 days)",
    )
    _add_key_filter(pmet_summary, dest="metrics_summary_key")
    add_json_output_switch(pmet_summary, dest="metrics_summary_json")


def _add_key_filter(parser: argparse.ArgumentParser, *, dest: str | None = None) -> None:
    parser.add_argument(flags.KEY, dest=dest, default=None, help="Filter by metric key")

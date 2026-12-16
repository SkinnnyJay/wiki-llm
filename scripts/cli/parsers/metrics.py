"""Argparse definitions for the metrics commands."""

from __future__ import annotations

import argparse

from cli.arguments import positive_int
from cli.ops_commands import cmd_metrics


def add_metrics(sub: argparse._SubParsersAction) -> None:
    pmet = sub.add_parser(
        "metrics",
        help="Operational metrics: record/query/stats/clear/report/summary (.metrics.jsonl)",
    )
    pmet_sub = pmet.add_subparsers(dest="metrics_sub", required=True)
    _add_record_and_query(pmet_sub)
    _add_stats_and_clear(pmet_sub)
    _add_report(pmet_sub)
    _add_summary(pmet_sub)
    pmet.set_defaults(func=cmd_metrics)


def _add_record_and_query(pmet_sub: argparse._SubParsersAction) -> None:
    pmet_rec = pmet_sub.add_parser("record", help="Write one metric entry")
    pmet_rec.add_argument("key", help="Metric key (e.g. search.query_ms)")
    pmet_rec.add_argument("value", help="Metric value (number or string)")
    pmet_rec.add_argument("--meta", default=None, help='JSON metadata, e.g. \'{"query":"auth"}\'')
    pmet_rec.add_argument("--tags", default="", help="Comma-separated tags")

    pmet_query = pmet_sub.add_parser("query", help="Read/filter metric records")
    pmet_query.add_argument("--key", default=None, help="Filter by metric key")
    pmet_query.add_argument("--since", default=None, help="Filter records after this ISO date")
    pmet_query.add_argument(
        "--limit",
        type=positive_int,
        default=100,
        help="Max records to return (default 100)",
    )
    pmet_query.add_argument(
        "--json", dest="metrics_json", action="store_true", help="Output as JSON"
    )


def _add_stats_and_clear(pmet_sub: argparse._SubParsersAction) -> None:
    pmet_sub.add_parser("stats", help="Summary: keys, counts, file size, date range")

    pmet_clear = pmet_sub.add_parser("clear", help="Truncate or prune old entries")
    pmet_clear.add_argument(
        "--before",
        default=None,
        help="Remove entries before this ISO date (omit to clear all)",
    )
    pmet_clear.add_argument("--yes", action="store_true", help="Confirm clear")


def _add_report(pmet_sub: argparse._SubParsersAction) -> None:
    pmet_report = pmet_sub.add_parser("report", help="Generate Chart.js HTML metrics dashboard")
    pmet_report.add_argument(
        "--since",
        dest="metrics_report_since",
        default=None,
        help="Filter records after this ISO date/time (default: last 30 days)",
    )
    pmet_report.add_argument(
        "--key", dest="metrics_report_key", default=None, help="Filter by metric key"
    )
    pmet_report.add_argument(
        "--out",
        dest="metrics_report_out",
        default=None,
        help="Output directory (default: .tmp/llm-wiki-metrics under cwd)",
    )


def _add_summary(pmet_sub: argparse._SubParsersAction) -> None:
    pmet_summary = pmet_sub.add_parser(
        "summary", help="Print metrics summary table for chat/terminal"
    )
    pmet_summary.add_argument(
        "--since",
        dest="metrics_summary_since",
        default=None,
        help="Filter records after this ISO date/time (default: last 30 days)",
    )
    pmet_summary.add_argument(
        "--key", dest="metrics_summary_key", default=None, help="Filter by metric key"
    )
    pmet_summary.add_argument(
        "--json",
        dest="metrics_summary_json",
        action="store_true",
        help="Output as JSON",
    )

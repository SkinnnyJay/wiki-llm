"""Argparse definitions for the benchmark commands."""

from __future__ import annotations

import argparse

from cli import flags, keys, words
from cli.arguments import nonnegative_int, positive_int
from cli.benchmark_context import SUITE_ALIASES, SUITE_CONVOMEM, SUITE_LME, SUITE_LOCOMO
from cli.ops_commands import cmd_benchmark
from cli.parsers.options import add_json_output_switch, add_json_switch, add_switch


def add_benchmark(sub: argparse._SubParsersAction) -> None:
    pbench = sub.add_parser(
        keys.BENCHMARK,
        help="Retrieval benchmarks (LME / LoCoMo / ConvoMem) and recorded metrics",
    )
    pbench_sub = pbench.add_subparsers(dest="benchmark_sub", required=True)

    pbench_sub.add_parser(
        words.SUITES,
        help="Describe peer benchmark suites (LME, LoCoMo, ConvoMem) and example commands",
    )
    _add_run(pbench_sub)
    _add_report_and_history(pbench_sub)
    _add_compare(pbench_sub)
    _add_analyze(pbench_sub)
    pbench.set_defaults(func=cmd_benchmark)


def _add_run(pbench_sub: argparse._SubParsersAction) -> None:
    pbench_run = pbench_sub.add_parser(words.RUN, help="Run a benchmark suite")
    pbench_run.add_argument(
        "benchmark_suite",
        nargs="?",
        default=SUITE_LME,
        choices=[*SUITE_ALIASES, SUITE_LOCOMO, SUITE_CONVOMEM],
        help="Suite: lme (LongMemEval), locomo, convomem (default: lme)",
    )
    pbench_run.add_argument(
        "--backend",
        dest="benchmark_backend",
        default=None,
        help=(
            "Search backend: fts5, grep, chromadb, hybrid, or all (default: config "
            "benchmark.search.backend)"
        ),
    )
    pbench_run.add_argument(
        "--compress",
        dest="benchmark_compress",
        default=None,
        help=(
            "Compressor: raw, steno, prune, extract, compact, or all (default: config "
            "benchmark.compress_method)"
        ),
    )
    pbench_run.add_argument(
        flags.LIMIT,
        dest="benchmark_limit",
        type=nonnegative_int,
        default=0,
        help="Max questions (0 = all)",
    )
    pbench_run.add_argument(
        "--top-k",
        dest="benchmark_top_k",
        type=positive_int,
        default=5,
        help="Recall/NDCG cutoff for primary headline metric (default: 5)",
    )
    pbench_run.add_argument(
        "--data",
        dest="benchmark_data",
        default=None,
        help="Path to dataset JSON (LME default: download to data cache)",
    )
    add_switch(
        pbench_run,
        "--no-metrics",
        dest="benchmark_no_metrics",
        help="Do not append metrics to .metrics.jsonl",
    )
    _add_run_peers(pbench_run)


def _add_run_peers(pbench_run: argparse.ArgumentParser) -> None:
    pbench_run.add_argument(
        "--peer",
        dest="benchmark_peer",
        action="append",
        default=None,
        help=(
            "Optional peer memory backend (mem0, mempalace, claude-mem, supermemory); "
            "repeat for multiple. Uses the same LongMemEval JSON as vault LME; "
            "installs/cache under benchmark.peers.cache_dir (not tracked in git)."
        ),
    )
    add_switch(
        pbench_run,
        "--strict-peers",
        dest="benchmark_strict_peers",
        help=(
            "Fail if any selected peer cannot run or throws during LME (also "
            "benchmark.peers.strict)."
        ),
    )


def _add_report_and_history(pbench_sub: argparse._SubParsersAction) -> None:
    pbench_report = pbench_sub.add_parser(words.REPORT, help="Print benchmark metric records")
    pbench_report.add_argument(
        flags.SINCE,
        dest="benchmark_since",
        default=None,
        help="Filter records after this ISO date/time",
    )
    add_json_output_switch(pbench_report, dest="benchmark_json")

    pbench_hist = pbench_sub.add_parser(
        words.HISTORY, help="Benchmark metric history (recent lines)"
    )
    pbench_hist.add_argument(
        flags.LIMIT,
        dest="benchmark_history_limit",
        type=positive_int,
        default=30,
        help="Max benchmark lines (default: 30)",
    )


def _add_compare(pbench_sub: argparse._SubParsersAction) -> None:
    pbench_cmp = pbench_sub.add_parser(
        words.COMPARE,
        help="Diff two LME snapshots (benchmark.lme.recall_at_5) by index into recent runs",
    )
    pbench_cmp.add_argument(
        "--a",
        dest="benchmark_compare_a",
        type=int,
        default=-2,
        help="Index into recent LME snapshots (default: -2)",
    )
    pbench_cmp.add_argument(
        "--b",
        dest="benchmark_compare_b",
        type=int,
        default=-1,
        help="Index into recent LME snapshots (default: -1)",
    )
    add_json_switch(
        pbench_cmp,
        dest="benchmark_compare_json",
        help="No-op: `benchmark compare` always emits JSON. Accepted for compatibility.",
    )


def _add_analyze(pbench_sub: argparse._SubParsersAction) -> None:
    pbench_analyze = pbench_sub.add_parser(
        words.ANALYZE,
        help="Summarize lme_failures.jsonl (buckets, question ids, LLM flags)",
    )
    pbench_analyze.add_argument(
        "--suite",
        dest="benchmark_analyze_suite",
        default=SUITE_LME,
        choices=[SUITE_LME],
        help="Which failure log (default: lme)",
    )
    pbench_analyze.add_argument(
        "--failures",
        dest="benchmark_failures_path",
        default=None,
        help="Path to JSONL (default: <vault>/.benchmarks/lme_failures.jsonl)",
    )
    add_json_switch(
        pbench_analyze,
        dest="benchmark_analyze_json",
        help="Emit full JSON (includes per-row records)",
    )

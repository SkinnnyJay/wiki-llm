"""`llm-wiki benchmark`: retrieval benchmarks (LME, LoCoMo, ConvoMem) and their metrics."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from lib.config_loader import load_config
from lib.paths import plugin_root, resolve_vault

from cli import keys, words
from cli.arguments import BenchmarkArgs
from cli.benchmark_context import SUITE_LME, BenchmarkContext
from cli.benchmark_run import run_suite

USAGE = "Usage: llm-wiki benchmark {run|suites|report|history|compare|analyze}"
COMMANDS_ALLOWED_WHEN_DISABLED = (words.ANALYZE, words.SUITES)
METRIC_PREFIX = "benchmark."
REPORT_JSON_ROWS = 2000
REPORT_TEXT_ROWS = 50
DEFAULT_HISTORY_LIMIT = 30
COMPARE_ROW_LIMIT = 500
MIN_ROWS_TO_COMPARE = 2
DEFAULT_COMPARE_A = -2
DEFAULT_COMPARE_B = -1
TIMESTAMP_CHARS = 19


def _benchmark_records(ctx: BenchmarkContext, since: str | None = None) -> list[dict[str, Any]]:
    from lib.metrics_report import load_metrics_records

    records = load_metrics_records(ctx.vault, ctx.cfg, since=since, limit=0)
    return [r for r in records if str(r.get("key", "")).startswith(METRIC_PREFIX)]


def _suites(_ctx: BenchmarkContext) -> int:
    from benchmarks.suite_help import describe_benchmark_suites

    print(describe_benchmark_suites(), end="")
    return 0


def _report(ctx: BenchmarkContext) -> int:
    bench = _benchmark_records(ctx, since=ctx.options.since)
    if ctx.options.json_out:
        print(json.dumps(bench[-REPORT_JSON_ROWS:], indent=2))
        return 0
    for r in bench[-REPORT_TEXT_ROWS:]:
        ts = r.get("ts", "")[:TIMESTAMP_CHARS]
        print(f"{ts}  {r.get('key')}={r.get(keys.VALUE)}  {r.get(keys.META, {})}")
    return 0


def _history(ctx: BenchmarkContext) -> int:
    hist_limit = ctx.options.history_limit or DEFAULT_HISTORY_LIMIT
    for r in _benchmark_records(ctx)[-hist_limit:]:
        print(f"{r.get('ts', '')[:TIMESTAMP_CHARS]}  {r.get('key')}={r.get(keys.VALUE)}")
    return 0


def _snapshot(row: dict[str, Any]) -> dict[str, Any]:
    return {"ts": row.get("ts"), "recall_at_5": row.get(keys.VALUE), "meta": row.get(keys.META)}


def _compare(ctx: BenchmarkContext) -> int:
    from lib.metrics_report import iter_benchmark_lme_snapshots

    rows = iter_benchmark_lme_snapshots(ctx.vault, ctx.cfg, limit=COMPARE_ROW_LIMIT)
    if len(rows) < MIN_ROWS_TO_COMPARE:
        print(
            "Need at least two benchmark.lme.recall_at_5 records in metrics JSONL.",
            file=sys.stderr,
        )
        return 1
    options = ctx.options
    ia = options.compare_a if options.compare_a is not None else DEFAULT_COMPARE_A
    ib = options.compare_b if options.compare_b is not None else DEFAULT_COMPARE_B
    out = {"a": _snapshot(rows[ia]), "b": _snapshot(rows[ib])}
    print(json.dumps(out, indent=2, default=str))
    return 0


def _analyze(ctx: BenchmarkContext) -> int:
    from benchmarks.lme_bench import analyze_lme_failures_log, format_lme_failures_analysis

    if (ctx.options.analyze_suite or SUITE_LME) != SUITE_LME:
        print("benchmark analyze: only --suite lme is supported", file=sys.stderr)
        return 1
    raw_path = ctx.options.failures_path
    if raw_path:
        fail_path = Path(str(raw_path)).resolve()
    else:
        results_dir = ctx.vault / str(ctx.bench_cfg.get("results_dir") or ".benchmarks")
        fail_path = results_dir / "lme_failures.jsonl"
    summary = analyze_lme_failures_log(fail_path)
    if ctx.options.analyze_json:
        print(json.dumps(summary, indent=2, default=str))
    else:
        print(format_lme_failures_analysis(summary), end="")
    return 0


_HANDLERS: dict[str, Callable[[BenchmarkContext], int]] = {
    "suites": _suites,
    "run": run_suite,
    "report": _report,
    "history": _history,
    "compare": _compare,
    "analyze": _analyze,
}


def cmd_benchmark(args: argparse.Namespace) -> int:
    """Run retrieval benchmarks (LME, LoCoMo, ConvoMem) and print metrics."""

    root = plugin_root()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    options = BenchmarkArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    ctx = BenchmarkContext(options, vault, cfg, cfg.get(keys.BENCHMARK) or {})
    enabled = ctx.bench_cfg.get(keys.ENABLED, True)
    if not enabled and options.command not in COMMANDS_ALLOWED_WHEN_DISABLED:
        print("benchmark.enabled is false in config.json", file=sys.stderr)
        return 1
    handler = _HANDLERS.get(options.command)
    if handler is None:
        print(USAGE, file=sys.stderr)
        return 1
    return handler(ctx)

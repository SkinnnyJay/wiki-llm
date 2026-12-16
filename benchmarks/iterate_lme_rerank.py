#!/usr/bin/env python3
"""
Drive many LME + rerank_llm trials, log metrics, emit JSONL/CSV/HTML chart.

Usage (from repo root):
  LLM_WIKI_BENCHMARK_LLM=1 python3 benchmarks/iterate_lme_rerank.py \\
    --iterations 150 --limit 50 --out-dir docs/memory/benchmarks/runs

Full headline eval (slow):
  --limit 0

Dry-run (print trial schedule only):
  --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from benchmarks.keys import ENV_BENCHMARK_LLM, MAIN_MODULE, STORE_TRUE, VAULT_FLAG
from benchmarks.rerank_iteration.html_report import _html_report
from benchmarks.rerank_iteration.paths import LOG_SUFFIX, SweepPaths
from benchmarks.rerank_iteration.schedule import _is_better, _trial_schedule

__all__ = ["_html_report", "_is_better", "_trial_schedule", "main"]

DRY_RUN_PREVIEW = 20


def _parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Iterate LME rerank micro-knobs with logging + HTML chart."
    )
    ap.add_argument("--iterations", type=int, default=150, help="Number of trials (default 150)")
    ap.add_argument("--limit", type=int, default=50, help="LME --limit (0 = full 500)")
    ap.add_argument(VAULT_FLAG, type=Path, default=None, help="Vault dir (default: temp dir)")
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=Path("docs/memory/benchmarks/runs"),
        help="Output directory",
    )
    ap.add_argument("--dry-run", action=STORE_TRUE, help="Print schedule; do not run benchmarks")
    ap.add_argument("--no-llm-env", action=STORE_TRUE, help="Do not set LLM_WIKI_BENCHMARK_LLM=1")
    return ap.parse_args()


def main() -> int:
    args = _parse_args()
    if not args.no_llm_env:
        os.environ.setdefault(ENV_BENCHMARK_LLM, "1")

    trials = _trial_schedule(args.iterations)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    paths = SweepPaths(args.out_dir.resolve(), stamp)

    if args.dry_run:
        for i, t in enumerate(trials[: min(DRY_RUN_PREVIEW, len(trials))]):
            print(f"{i}: {json.dumps(t)}")
        name = paths.file(LOG_SUFFIX).name
        print(f"... ({len(trials)} total) — would write {name}")
        return 0

    paths.out_dir.mkdir(parents=True, exist_ok=True)

    from benchmarks.rerank_iteration.runner import Sweep

    sweep = Sweep(args.vault, args.limit)
    sweep.run(trials, paths)
    sweep.write_best(paths)

    print(
        f"\nWrote:\n  {paths.file(LOG_SUFFIX)}\n  {paths.file('.csv')}\n  {paths.file('.html')}\n"
        f"  {paths.file('_best.json')}",
        file=sys.stderr,
    )
    return 0


if __name__ == MAIN_MODULE:
    raise SystemExit(main())

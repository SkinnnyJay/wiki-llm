#!/usr/bin/env python3
"""LME (long-memory retrieval) benchmark runner for wiki-llm search backends."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from benchmarks.keys import (
    AUTO_RECORD_METRICS,
    BENCHMARK,
    COMPRESS_METHOD,
    DEFAULT_DATA_CACHE_DIR,
    FTS5_BACKEND,
    MAIN_MODULE,
    RAW_COMPRESSOR,
    STORE_TRUE,
    SUMMARY,
    VAULT_FLAG,
)
from benchmarks.lme_run.dataset import _load_lme_data, download_dataset, paths_to_session_order
from benchmarks.lme_run.failures import (
    _classify_lme_failure,
    _gold_sid_in_paths,
    analyze_lme_failures_log,
    format_lme_failures_analysis,
)
from benchmarks.lme_run.report import complete_lme_derived_suite, finalize_lme_run
from benchmarks.lme_run.runner import run_lme

__all__ = [
    "_classify_lme_failure",
    "_gold_sid_in_paths",
    "_load_lme_data",
    "analyze_lme_failures_log",
    "complete_lme_derived_suite",
    "download_dataset",
    "finalize_lme_run",
    "format_lme_failures_analysis",
    "main",
    "paths_to_session_order",
    "run_lme",
]


def main() -> int:
    ap = argparse.ArgumentParser(description="LME benchmark for wiki-llm")
    ap.add_argument("--data", type=Path, default=None, help="Path to cleaned JSON")
    ap.add_argument(VAULT_FLAG, type=Path, default=None)
    ap.add_argument("--backend", default=FTS5_BACKEND)
    ap.add_argument("--compress", default=RAW_COMPRESSOR)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-write-metrics", action=STORE_TRUE)
    args = ap.parse_args()

    from lib.config_loader import load_config

    cache = Path(os.path.expanduser(DEFAULT_DATA_CACHE_DIR))
    data_path = args.data or download_dataset(cache)

    vault = args.vault or Path.cwd() / ".tmp" / "llm-wiki-bench-vault"
    vault.mkdir(parents=True, exist_ok=True)
    cfg = load_config(vault)
    if args.no_write_metrics:
        cfg.setdefault(BENCHMARK, {})[AUTO_RECORD_METRICS] = False
    cfg.setdefault(BENCHMARK, {})[COMPRESS_METHOD] = args.compress

    print(json.dumps({"data": str(data_path), "vault": str(vault)}, indent=2))
    result = run_lme(
        data_path,
        vault,
        cfg,
        backend=args.backend,
        compressor_name=args.compress,
        limit=args.limit,
    )
    print(json.dumps(result[SUMMARY], indent=2))

    fail_path = finalize_lme_run(
        vault,
        cfg,
        result,
        backend=args.backend,
        compressor=args.compress,
        limit=int(args.limit or 0),
    )
    print(f"Failures log: {fail_path}")
    return 0


if __name__ == MAIN_MODULE:
    raise SystemExit(main())

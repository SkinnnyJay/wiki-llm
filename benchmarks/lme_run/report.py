"""Write the failures log and record metrics after a run."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from benchmarks.bench_harness import (
    append_repo_benchmark_runs_jsonl,
    build_benchmark_record_meta,
    record_benchmark_metrics,
    write_benchmark_run_sidecar,
)
from benchmarks.harness.records import benchmark_llm_env_enabled, rerank_settings
from benchmarks.keys import (
    BENCHMARK,
    DEFAULT_RESULTS_DIR,
    ELAPSED_S,
    ENCODING,
    FAILURES,
    INVOKE,
    RECALL_AT_5,
    RESULTS_DIR,
    SUITE_LME,
    SUMMARY,
)


@dataclass
class _Finalize:
    backend: str
    compressor: str
    limit: int = 0
    suite: str = SUITE_LME


@dataclass
class _Derived:
    suite: str
    backend: str
    compressor: str
    entry_count: int


def write_failures_log(vault: Path, cfg: dict, name: str, failures: list[dict[str, Any]]) -> Path:
    results_dir = vault / (cfg.get(BENCHMARK) or {}).get(RESULTS_DIR, DEFAULT_RESULTS_DIR)
    results_dir.mkdir(parents=True, exist_ok=True)
    fail_path = results_dir / name
    with fail_path.open("w", encoding=ENCODING) as ff:
        for row in failures:
            ff.write(json.dumps(row) + "\n")
    return fail_path


def finalize_lme_run(vault: Path, cfg: dict, result: dict, **options: Any) -> Path:
    """Write failures JSONL and record benchmark metrics (same as CLI post-run).

    Options: ``backend``, ``compressor`` (required), ``limit``, ``suite``.
    """
    opts = _Finalize(**options)
    fail_name = f"{opts.suite}_failures.jsonl"
    fail_path = write_failures_log(vault, cfg, fail_name, result[FAILURES])
    summary = result[SUMMARY]
    meta = build_benchmark_record_meta(
        cfg,
        suite=opts.suite,
        backend=opts.backend,
        compressor=opts.compressor,
        summary=summary,
        limit=opts.limit,
        llm_flag=benchmark_llm_env_enabled(),
        rerank_invoke=str(rerank_settings(cfg).get(INVOKE, "")),
    )
    record_benchmark_metrics(
        vault,
        cfg,
        suite=opts.suite,
        backend=opts.backend,
        compressor=opts.compressor,
        metrics={
            RECALL_AT_5: float(summary[RECALL_AT_5]),
            "recall_at_10": float(summary["recall_at_10"]),
            "ndcg_at_10": float(summary["ndcg_at_10"]),
            FAILURES: float(summary[FAILURES]),
            ELAPSED_S: float(summary[ELAPSED_S]),
        },
        meta=meta,
    )
    append_repo_benchmark_runs_jsonl(cfg, summary=summary, vault=vault)
    write_benchmark_run_sidecar(vault, cfg, suite=opts.suite, summary=summary, result=result)
    return fail_path


def complete_lme_derived_suite(vault: Path, cfg: dict, result: dict, **options: Any) -> dict:
    """Label LoCoMo/ConvoMem results and record metrics (same harness as LME).

    Options: ``suite``, ``backend``, ``compressor``, ``entry_count`` (all required).
    """
    opts = _Derived(**options)
    summary = dict(result[SUMMARY])
    summary["suite"] = opts.suite
    summary["status"] = "ok"
    summary["questions_evaluated"] = summary.get("questions", 0)
    out = {SUMMARY: summary, FAILURES: result[FAILURES]}
    finalize_lme_run(
        vault,
        cfg,
        out,
        backend=opts.backend,
        compressor=opts.compressor,
        limit=opts.entry_count,
        suite=opts.suite,
    )
    return out

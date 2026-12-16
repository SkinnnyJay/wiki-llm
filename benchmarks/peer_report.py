"""Persist one peer's LME result: failures log, metrics and repo run line."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.metrics import MetricsRecorder

from benchmarks.bench_harness import (
    append_repo_benchmark_runs_jsonl,
    build_benchmark_record_meta,
)
from benchmarks.harness.records import benchmark_metrics_recorder
from benchmarks.keys import ELAPSED_S, FAILURES, PEER, RAW_COMPRESSOR, RECALL_AT_5
from benchmarks.lme_run.report import write_failures_log

PEER_METRICS = (RECALL_AT_5, FAILURES, ELAPSED_S)
DIMENSIONS = ("data_integrity", "simplicity", "integration", "arch_maturity")


@dataclass
class _PeerResult:
    peer_id: str
    summary: dict[str, Any]
    dimensions: Any
    failures: list[dict[str, Any]]
    limit: int


def _record_metrics(recorder: MetricsRecorder, cfg: dict, result: _PeerResult) -> None:
    peer_id = result.peer_id
    meta = build_benchmark_record_meta(
        cfg,
        suite=f"peer.{peer_id}",
        backend=PEER,
        compressor=RAW_COMPRESSOR,
        summary=result.summary,
        limit=result.limit,
        llm_flag=False,
        rerank_invoke="",
    )
    meta[PEER] = peer_id
    prefix = f"benchmark.peer.{peer_id}"

    def record(name: str, value: float) -> None:
        recorder.record(f"{prefix}.{name}", float(value), meta=meta, tags=[PEER, peer_id])

    for key in PEER_METRICS:
        record(key, result.summary[key])
    for key in DIMENSIONS:
        val = getattr(result.dimensions, key, None)
        if val is not None:
            record(f"dimensions.{key}", val)
    overall = result.dimensions.overall()
    if overall is not None:
        record("dimensions.overall", overall)


def finalize_peer_lme_run(vault: Path, cfg: dict, **fields: Any) -> Path:
    """Write failures JSONL and append ``benchmark.peer.<id>.*`` metrics.

    Fields: ``peer_id``, ``summary``, ``dimensions``, ``failures``, ``limit`` (all required).
    """
    result = _PeerResult(**fields)
    safe = result.peer_id.replace("/", "_").replace(".", "_")
    fail_path = write_failures_log(vault, cfg, f"peer_{safe}_failures.jsonl", result.failures)
    recorder = benchmark_metrics_recorder(vault, cfg)
    if recorder is None:
        return fail_path
    _record_metrics(recorder, cfg, result)
    append_repo_benchmark_runs_jsonl(cfg, summary=result.summary, vault=vault)
    return fail_path

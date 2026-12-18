"""Record benchmark results: lineage metadata, repo JSONL, sidecars and metrics."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lib.config_loader import deep_merge
from lib.metrics import MetricsRecorder
from lib.path_safety import resolve_under

from benchmarks.keys import (
    AUTO_RECORD_METRICS,
    BACKEND,
    BENCHMARK,
    CONFIG_HASH,
    DEFAULT_RESULTS_DIR,
    ELAPSED_S,
    ENCODING,
    ENV_BENCHMARK_LLM,
    FAILURE_BUCKET_COUNTS,
    FAILURE_COUNT,
    FAILURES,
    INVOKE,
    NDCG_AT_5,
    RECALL_AT_5,
    RERANK_LLM,
    RESULTS_DIR,
    SEARCH,
    SUITE,
    SUMMARY,
    TRUTHY_ENV_VALUES,
)

SHORT_HASH_CHARS = 12
GIT_TIMEOUT_SECONDS = 5
DEFAULT_RUNS_JSONL = "docs/memory/benchmarks/metrics/runs.jsonl"
RUNS_JSONL_SUMMARY_KEYS = (
    SUITE,
    BACKEND,
    "compressor",
    "questions",
    ELAPSED_S,
    CONFIG_HASH,
    "recall_at_1",
    "recall_at_3",
    RECALL_AT_5,
    "recall_at_10",
    NDCG_AT_5,
    "ndcg_at_10",
    FAILURES,
    FAILURE_BUCKET_COUNTS,
    "token_ratio_mean",
    "llm_adaptive_skips",
    "llm_adaptive_confidence_mean",
)


def git_sha_short(repo: Path | None = None) -> str:
    """Best-effort short git SHA for benchmark lineage (empty if not a git checkout)."""
    try:
        root = repo
        if root is None:
            from lib.paths import plugin_root

            root = plugin_root()
        proc = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
        )
        if proc.returncode == 0 and proc.stdout:
            return proc.stdout.strip()[:SHORT_HASH_CHARS]
    except (OSError, subprocess.TimeoutExpired):
        pass
    return ""


def config_hash(cfg: dict[str, Any]) -> str:
    """Stable short hash of benchmark-relevant config for logs."""
    sub = {k: cfg.get(k) for k in (BENCHMARK, "mcp", "performance")}
    blob = json.dumps(sub, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:SHORT_HASH_CHARS]


@dataclass
class _RecordMeta:
    suite: str
    backend: str
    compressor: str
    summary: dict[str, Any]
    limit: int = 0
    llm_flag: bool = False
    rerank_invoke: str | None = None


def build_benchmark_record_meta(cfg: dict[str, Any], **fields: Any) -> dict[str, Any]:
    """
    Fields: ``suite``, ``backend``, ``compressor``, ``summary`` (all required),
    ``limit``, ``llm_flag``, ``rerank_invoke``.
    """
    record = _RecordMeta(**fields)
    ch = record.summary.get(CONFIG_HASH) or config_hash(cfg)
    meta: dict[str, Any] = {
        "suite": record.suite,
        "config_hash": ch,
        "limit": int(record.limit),
        "llm_flag": record.llm_flag,
        "rerank_invoke": record.rerank_invoke or "",
        "git_sha": git_sha_short(),
    }
    fbc = record.summary.get(FAILURE_BUCKET_COUNTS)
    if isinstance(fbc, dict):
        meta[FAILURE_BUCKET_COUNTS] = fbc
    return meta


def benchmark_llm_env_enabled() -> bool:
    return str(os.environ.get(ENV_BENCHMARK_LLM, "")).lower() in TRUTHY_ENV_VALUES


def rerank_settings(cfg: dict[str, Any]) -> dict[str, Any]:
    """The ``benchmark.search.rerank_llm`` block, or an empty dict."""
    return ((cfg.get(BENCHMARK) or {}).get(SEARCH) or {}).get(RERANK_LLM) or {}


def _runs_line(cfg: dict[str, Any], summary: dict[str, Any], vault: Path) -> dict[str, Any]:
    rl = rerank_settings(cfg)
    return {
        "ts": datetime.now(UTC).isoformat(),
        "vault": str(vault),
        **{k: summary[k] for k in summary if k in RUNS_JSONL_SUMMARY_KEYS},
        "llm_flag": benchmark_llm_env_enabled(),
        "rerank_invoke": str(rl.get(INVOKE, "")),
    }


def append_repo_benchmark_runs_jsonl(
    cfg: dict[str, Any],
    *,
    summary: dict[str, Any],
    vault: Path,
) -> Path | None:
    """Append one chart-friendly line under repo docs/memory/benchmarks/metrics/runs.jsonl when
    enabled."""
    bcfg = cfg.get(BENCHMARK) or {}
    if not bcfg.get("append_repo_runs_jsonl", False):
        return None
    try:
        from lib.paths import plugin_root

        root = plugin_root()
    except Exception:
        return None
    rel = str(bcfg.get("repo_runs_jsonl_path", DEFAULT_RUNS_JSONL))
    path = resolve_under(root, rel, allow_absolute=False)
    if path is None:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    line = _runs_line(cfg, summary, vault)
    try:
        with path.open("a", encoding=ENCODING) as f:
            f.write(json.dumps(line, default=str) + "\n")
    except OSError:
        return None
    return path


def write_benchmark_run_sidecar(
    vault: Path,
    cfg: dict[str, Any],
    *,
    suite: str,
    summary: dict[str, Any],
    result: dict[str, Any],
) -> Path | None:
    """Optional JSON snapshot under .benchmarks/runs/."""
    bcfg = cfg.get(BENCHMARK) or {}
    if not bcfg.get("write_run_sidecar", True):
        return None
    results_dir = vault / bcfg.get(RESULTS_DIR, DEFAULT_RESULTS_DIR)
    runs_dir = results_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    h = str(summary.get(CONFIG_HASH, "nohash"))[:SHORT_HASH_CHARS]
    name = f"{ts}_{suite}_{summary.get(BACKEND, '')}_{h}.json"
    path = runs_dir / name
    payload = {
        SUITE: suite,
        SUMMARY: summary,
        FAILURE_COUNT: len(result.get(FAILURES) or []),
    }
    try:
        path.write_text(json.dumps(payload, indent=2, default=str), encoding=ENCODING)
    except OSError:
        return None
    return path


@dataclass
class _MetricsRecord:
    suite: str
    backend: str
    compressor: str
    metrics: dict[str, float]
    meta: dict[str, Any] | None = None


def benchmark_metrics_recorder(vault: Path, cfg: dict[str, Any]) -> MetricsRecorder | None:
    """A recorder for benchmark metrics, or None when recording is switched off."""
    bcfg = cfg.get(BENCHMARK) or {}
    if not bcfg.get(AUTO_RECORD_METRICS, True):
        return None
    cfg_m = deep_merge(cfg, {"metrics": {"enabled": True}})
    m = MetricsRecorder(vault, cfg_m)
    return m if m.enabled else None


def record_benchmark_metrics(vault: Path, cfg: dict[str, Any], **fields: Any) -> None:
    """
    Fields: ``suite``, ``backend``, ``compressor``, ``metrics`` (all required), ``meta``.
    """
    record = _MetricsRecord(**fields)
    m = benchmark_metrics_recorder(vault, cfg)
    if m is None:
        return
    tags = [record.suite, record.backend, record.compressor]
    for key, val in record.metrics.items():
        m.record(
            f"benchmark.{record.suite}.{key}",
            val,
            meta={
                **(record.meta or {}),
                BACKEND: record.backend,
                "compressor": record.compressor,
            },
            tags=tags,
        )

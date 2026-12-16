"""MCP benchmark tool handlers."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ingest.constants import ENABLED_KEY
from lib.config_loader import load_config
from lib.paths import plugin_root

from mcp.constants import (
    BENCHMARK_KEY,
    BENCHMARK_LLM_ENV,
    FTS5,
    SUITE_CONVOMEM,
    SUITE_LME,
    SUITE_LOCOMO,
    SUITE_LONGMEMEVAL,
)
from mcp.ctx import (
    benchmark_cache_dir,
    get_cfg,
    no_vault,
    require_vault,
    safe_benchmark_data_path,
    vault_ok,
)
from mcp.params import spread_params

Config = dict[str, Any]
DEFAULT_TOP_K = 5
SUMMARY_KEY = "summary"


def tool_wiki_benchmark_suites() -> dict[str, Any]:
    """Describe benchmark suites (same text as `llm-wiki benchmark suites`)."""
    if not vault_ok():
        return no_vault()
    _add_plugin_root_to_path()
    from benchmarks.suite_help import describe_benchmark_suites

    return {"text": describe_benchmark_suites()}


@dataclass
class BenchmarkParams:
    suite: str = SUITE_LME
    limit: int = 10
    backend: str = FTS5
    compressor: str = "raw"
    use_llm: bool = False
    top_k: int = DEFAULT_TOP_K
    data_path: str = ""
    no_metrics: bool = False
    peers: list[str] | None = None
    strict_peers: bool = False


def _add_plugin_root_to_path() -> None:
    root = plugin_root()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))


@contextmanager
def _llm_env(use_llm: bool) -> Iterator[None]:
    """Turn the benchmark LLM switch on for one run, then restore what was there."""
    old_llm = os.environ.get(BENCHMARK_LLM_ENV)
    try:
        if use_llm:
            os.environ[BENCHMARK_LLM_ENV] = "1"
        yield
    finally:
        if old_llm is None:
            os.environ.pop(BENCHMARK_LLM_ENV, None)
        else:
            os.environ[BENCHMARK_LLM_ENV] = old_llm


def _run_peers(
    params: BenchmarkParams, lme_data: Any, vault: Path, cfg_run: Config, peer_ids: list[str]
) -> dict[str, Any]:
    from benchmarks.peer_lme import run_lme_peers

    peers_cfg = (get_cfg().get(BENCHMARK_KEY) or {}).get("peers") or {}
    strict = bool(params.strict_peers) or bool(peers_cfg.get("strict", False))
    try:
        return run_lme_peers(
            lme_data,
            vault,
            cfg_run,
            peer_ids=peer_ids,
            limit=params.limit,
            top_k=params.top_k,
            strict_peers=strict,
        )
    except RuntimeError as e:
        return {"error": str(e)}


def _run_lme_suite(
    params: BenchmarkParams, vault: Path, cfg_run: Config, data: Path | None
) -> dict[str, Any]:
    from benchmarks.lme_bench import download_dataset, finalize_lme_run, run_lme

    cache = benchmark_cache_dir(get_cfg().get(BENCHMARK_KEY) or {})
    lme_data = download_dataset(cache) if data is None else data
    peer_ids = [str(x) for x in (params.peers or []) if str(x).strip()]
    if peer_ids:
        return _run_peers(params, lme_data, vault, cfg_run, peer_ids)
    result = run_lme(
        lme_data,
        vault,
        cfg_run,
        backend=params.backend,
        compressor_name=params.compressor,
        limit=params.limit,
        top_k=params.top_k,
    )
    fail_path = finalize_lme_run(
        vault,
        cfg_run,
        result,
        backend=params.backend,
        compressor=params.compressor,
    )
    return {
        SUMMARY_KEY: result[SUMMARY_KEY],
        "failure_count": len(result["failures"]),
        "failures_log": str(fail_path),
    }


def _run_suite(
    params: BenchmarkParams, vault: Path, cfg_run: Config, data: Path | None
) -> dict[str, Any]:
    suite = params.suite
    suite_norm = SUITE_LME if suite in (SUITE_LME, SUITE_LONGMEMEVAL) else str(suite).lower()
    if suite_norm == SUITE_LME:
        return _run_lme_suite(params, vault, cfg_run, data)
    if suite_norm == SUITE_LOCOMO:
        from benchmarks.locomo_bench import run_locomo

        report = run_locomo(vault, cfg_run, limit=params.limit, data_path=data)
        return {SUMMARY_KEY: report.get(SUMMARY_KEY, {})}
    if suite_norm == SUITE_CONVOMEM:
        from benchmarks.convomem_bench import run_convomem

        report = run_convomem(vault, cfg_run, limit=params.limit, data_path=data)
        return {SUMMARY_KEY: report.get(SUMMARY_KEY, {})}
    return {
        "error": f"unknown suite: {suite}",
        "hint": "use lme | locomo | convomem",
    }


@spread_params(BenchmarkParams)
def tool_wiki_benchmark_run(params: BenchmarkParams) -> dict[str, Any]:
    """
    Run a retrieval benchmark (LME, LoCoMo, ConvoMem) using the vault's config.
    Set use_llm true to set LLM_WIKI_BENCHMARK_LLM=1 for this run (API or CLI rerank per config).
    data_path: optional dataset file/dir; must be under the vault or benchmark cache (see CLI
    --data).
    """
    if not vault_ok():
        return no_vault()
    vault = require_vault()
    bcfg = get_cfg().get(BENCHMARK_KEY) or {}
    if not bcfg.get(ENABLED_KEY, True):
        return {
            "error": "benchmark.enabled is false",
            "hint": "Set benchmark.enabled to true in config.json",
        }
    try:
        data_resolved = safe_benchmark_data_path(params.data_path)
    except ValueError as e:
        return {"error": str(e)}
    _add_plugin_root_to_path()
    with _llm_env(params.use_llm):
        cfg_run = load_config(vault)
        cfg_run.setdefault(BENCHMARK_KEY, {})["auto_record_metrics"] = not bool(params.no_metrics)
        cfg_run.setdefault(BENCHMARK_KEY, {})["compress_method"] = params.compressor
        normalized = replace(
            params,
            backend=str(params.backend).lower(),
            limit=int(params.limit),
            top_k=int(params.top_k) if int(params.top_k) > 0 else DEFAULT_TOP_K,
        )
        return _run_suite(normalized, vault, cfg_run, data_resolved)

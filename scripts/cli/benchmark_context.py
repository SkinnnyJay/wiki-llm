"""Shared state and per-run config for `llm-wiki benchmark`."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.config_loader import load_config

from cli import keys
from cli.arguments import BenchmarkArgs

SUITE_LME = "lme"
SUITE_ALIASES = (SUITE_LME, "longmemeval")
SUITE_LOCOMO = "locomo"
SUITE_CONVOMEM = "convomem"


@dataclass(frozen=True)
class BenchmarkContext:
    options: BenchmarkArgs
    vault: Path
    cfg: dict[str, Any]
    bench_cfg: dict[str, Any]


def _benchmark_run_config(
    vault: Path, *, no_metrics: bool, compress: str | None = None
) -> dict[str, object]:
    """A fresh, fully-resolved config for one benchmark run, with `--no-metrics` applied."""
    run_cfg = load_config(vault)
    bench: dict[str, object] = run_cfg.setdefault(keys.BENCHMARK, {})
    if no_metrics:
        bench["auto_record_metrics"] = False
    if compress is not None:
        bench[keys.COMPRESS_METHOD] = compress
    return run_cfg

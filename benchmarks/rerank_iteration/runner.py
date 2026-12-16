"""Run each trial, log it as it finishes and keep the best one."""

from __future__ import annotations

import csv
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, TextIO

from lib.config_loader import DEFAULTS, deep_merge

from benchmarks.keys import (
    BENCHMARK,
    DATA_CACHE_DIR,
    DEFAULT_DATA_CACHE_DIR,
    ELAPSED_S,
    ENCODING,
    ERROR,
    FAILURES,
    FTS5_BACKEND,
    NDCG_AT_5,
    RAW_COMPRESSOR,
    RECALL_AT_5,
    RERANK_LLM,
    SEARCH,
    SUMMARY,
)
from benchmarks.lme_bench import download_dataset, run_lme
from benchmarks.rerank_iteration.html_report import _html_report
from benchmarks.rerank_iteration.paths import LOG_SUFFIX, SweepPaths
from benchmarks.rerank_iteration.schedule import _is_better

CSV_COLUMNS = [
    "iteration",
    RECALL_AT_5,
    FAILURES,
    ELAPSED_S,
    NDCG_AT_5,
    "trial_json",
    "best_so_far",
]


def _with_rerank(cfg: dict[str, Any], patch: dict[str, Any]) -> None:
    """Merge ``patch`` into the ``benchmark.search.rerank_llm`` block of ``cfg``."""
    search = (cfg.get(BENCHMARK) or {}).get(SEARCH, {})
    cfg.setdefault(BENCHMARK, {})[SEARCH] = {
        **search,
        RERANK_LLM: {**search.get(RERANK_LLM, {}), **patch},
    }


def _vault_dir(requested: Path | None) -> Path:
    if requested is None:
        return Path(tempfile.mkdtemp(prefix="lme_iter_"))
    vault = Path(requested).resolve()
    vault.mkdir(parents=True, exist_ok=True)
    return vault


class Sweep:
    def __init__(self, vault: Path | None, limit: int) -> None:
        self.vault = _vault_dir(vault)
        self.limit = limit
        self.cfg = deep_merge(DEFAULTS, {})
        _with_rerank(self.cfg, {"enabled": True, "benchmark_auto": True})
        cache = (self.cfg.get(BENCHMARK) or {}).get(DATA_CACHE_DIR, DEFAULT_DATA_CACHE_DIR)
        self.data_path = download_dataset(Path(os.path.expanduser(cache)))
        self.rows: list[dict[str, Any]] = []
        self.best_summary: dict[str, Any] | None = None
        self.best_trial: dict[str, Any] | None = None

    def _run_trial(self, trial: dict[str, Any]) -> dict[str, Any]:
        cfg = deep_merge(self.cfg, {})
        _with_rerank(cfg, trial)
        return run_lme(
            self.data_path,
            self.vault,
            cfg,
            backend=FTS5_BACKEND,
            compressor_name=RAW_COMPRESSOR,
            limit=self.limit,
            top_k=5,
        )

    def _record(self, record: dict[str, Any], log: TextIO) -> None:
        self.rows.append(record)
        log.write(json.dumps(record, default=str) + "\n")

    def _iterate(self, it: int, trial: dict[str, Any], total: int, log: TextIO, table: Any) -> None:
        t0 = time.monotonic()
        try:
            result = self._run_trial(trial)
        except Exception as exc:
            self._record(
                {
                    "iteration": it,
                    "trial": trial,
                    ERROR: str(exc),
                    SUMMARY: {},
                    "best_so_far": False,
                },
                log,
            )
            table.writerow([it, "", "", "", "", json.dumps(trial), False])
            print(f"[{it + 1}/{total}] ERROR {exc}", flush=True)
            return

        summary = result.get(SUMMARY, {})
        wall = time.monotonic() - t0
        improved = True if self.best_summary is None else _is_better(summary, self.best_summary)
        if improved:
            self.best_summary = dict(summary)
            self.best_trial = dict(trial)
        best = self.best_summary
        self._record(
            {
                "iteration": it,
                "trial": trial,
                SUMMARY: summary,
                "wall_s": round(wall, 2),
                "best_so_far": bool(improved),
                "rolling_best_r5": best.get(RECALL_AT_5) if best else None,
                "rolling_best_failures": best.get(FAILURES) if best else None,
            },
            log,
        )
        table.writerow(
            [
                it,
                summary.get(RECALL_AT_5),
                summary.get(FAILURES),
                summary.get(ELAPSED_S),
                summary.get(NDCG_AT_5),
                json.dumps(trial),
                improved,
            ]
        )
        print(
            f"[{it + 1}/{total}] R@5={summary.get(RECALL_AT_5)} "
            f"fail={summary.get(FAILURES)} best={improved} trial={trial}",
            flush=True,
        )

    def run(self, trials: list[dict[str, Any]], paths: SweepPaths) -> None:
        with (
            paths.file(LOG_SUFFIX).open("w", encoding=ENCODING) as fjsonl,
            paths.file(".csv").open("w", encoding=ENCODING, newline="") as fcsv,
        ):
            table = csv.writer(fcsv)
            table.writerow(CSV_COLUMNS)
            for it, trial in enumerate(trials):
                self._iterate(it, trial, len(trials), fjsonl, table)

    def write_best(self, paths: SweepPaths) -> None:
        best = self.best_summary
        payload: dict[str, Any] = {
            RECALL_AT_5: best.get(RECALL_AT_5) if best else None,
            FAILURES: best.get(FAILURES) if best else None,
            "trial": self.best_trial,
            SUMMARY: best,
        }
        paths.file("_best.json").write_text(
            json.dumps(payload, indent=2, default=str), encoding=ENCODING
        )
        paths.file(".html").write_text(
            _html_report(self.rows, {**payload, "trial": self.best_trial}), encoding=ENCODING
        )

"""`llm-wiki benchmark run`: execute the LME, LoCoMo and ConvoMem suites."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from lib import choices, layout

from cli import defaults, keys, words
from cli.benchmark_context import (
    SUITE_ALIASES,
    SUITE_CONVOMEM,
    SUITE_LME,
    SUITE_LOCOMO,
    BenchmarkContext,
    _benchmark_run_config,
)

ALL_CHOICE = "all"
ALL_COMPRESSORS = ("raw", choices.STENO, words.PRUNE, choices.EXTRACT, choices.COMPACT)
DEFAULT_COMPRESSOR = "raw"
DEFAULT_CACHE_DIR = layout.BENCHMARK_CACHE_DIR
DEFAULT_TOP_K = 5


@dataclass(frozen=True)
class _LmeRun:
    ctx: BenchmarkContext
    data_path: Path
    limit: int
    top_k: int


def _expand(choice: str, every: tuple[str, ...]) -> list[str]:
    lowered = choice.lower()
    return list(every) if lowered == ALL_CHOICE else [lowered]


def _selected_backends(ctx: BenchmarkContext) -> list[str]:
    backend = ctx.options.backend
    if backend is None:
        backend = (ctx.bench_cfg.get(keys.SEARCH) or {}).get(
            keys.BACKEND, defaults.DEFAULT_SEARCH_BACKEND
        )
    return _expand(str(backend), defaults.SEARCH_BACKENDS)


def _selected_compressors(ctx: BenchmarkContext) -> list[str]:
    compress = ctx.options.compress
    if compress is None:
        compress = ctx.bench_cfg.get(keys.COMPRESS_METHOD, DEFAULT_COMPRESSOR)
    return _expand(str(compress), ALL_COMPRESSORS)


def _run_peers(run: _LmeRun, peer_ids: list[str]) -> int:
    from benchmarks.peer_lme import run_lme_peers

    ctx = run.ctx
    strict_peers = ctx.options.strict_peers or bool(
        (ctx.bench_cfg.get("peers") or {}).get("strict", False)
    )
    cfg_run = _benchmark_run_config(ctx.vault, no_metrics=ctx.options.no_metrics)
    try:
        out = run_lme_peers(
            run.data_path,
            ctx.vault,
            cfg_run,
            peer_ids=peer_ids,
            limit=run.limit,
            top_k=run.top_k,
            strict_peers=strict_peers,
        )
    except RuntimeError as e:
        print(str(e), file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, default=str))
    return 0


def _run_grid(run: _LmeRun, backends: list[str], compressors: list[str]) -> int:
    from benchmarks.lme_bench import finalize_lme_run, run_lme

    ctx = run.ctx
    last_fail: Path | None = None
    for be in backends:
        for comp in compressors:
            cfg_run = _benchmark_run_config(
                ctx.vault, no_metrics=ctx.options.no_metrics, compress=comp
            )
            result = run_lme(
                run.data_path,
                ctx.vault,
                cfg_run,
                backend=be,
                compressor_name=comp,
                limit=run.limit,
                top_k=run.top_k,
            )
            print(json.dumps(result[words.SUMMARY], indent=2))
            last_fail = finalize_lme_run(
                ctx.vault,
                cfg_run,
                result,
                backend=be,
                compressor=comp,
                limit=run.limit,
            )
    if last_fail is not None:
        print(f"Failures log (last run): {last_fail}", file=sys.stderr)
    return 0


def _run_lme_suite(ctx: BenchmarkContext) -> int:
    from benchmarks.lme_bench import download_dataset

    backends = _selected_backends(ctx)
    compressors = _selected_compressors(ctx)
    options = ctx.options
    cache = Path(os.path.expanduser(ctx.bench_cfg.get("data_cache_dir", DEFAULT_CACHE_DIR)))
    data_path = Path(options.data).resolve() if options.data else download_dataset(cache)
    run = _LmeRun(ctx, data_path, options.limit or 0, options.top_k or DEFAULT_TOP_K)
    if options.peers:
        return _run_peers(run, list(options.peers))
    return _run_grid(run, backends, compressors)


def _run_conversation_suite(ctx: BenchmarkContext, suite: str) -> int:
    if suite == SUITE_LOCOMO:
        from benchmarks.locomo_bench import run_locomo as run_peer
    else:
        from benchmarks.convomem_bench import run_convomem as run_peer

    options = ctx.options
    out = run_peer(
        ctx.vault,
        _benchmark_run_config(ctx.vault, no_metrics=options.no_metrics),
        limit=options.limit or 0,
        data_path=Path(options.data).resolve() if options.data else None,
    )
    print(json.dumps(out.get(words.SUMMARY, out), indent=2))
    return 0


def run_suite(ctx: BenchmarkContext) -> int:
    raw_suite = ctx.options.suite or SUITE_LME
    suite = SUITE_LME if raw_suite in SUITE_ALIASES else raw_suite
    if suite == SUITE_LME:
        return _run_lme_suite(ctx)
    if suite in (SUITE_LOCOMO, SUITE_CONVOMEM):
        return _run_conversation_suite(ctx, suite)
    print(f"Unknown benchmark suite: {suite}", file=sys.stderr)
    return 1

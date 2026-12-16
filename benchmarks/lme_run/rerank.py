"""The LLM rerank stage of an LME run."""

from __future__ import annotations

import concurrent.futures
import os
import sys
from pathlib import Path
from typing import Any

from benchmarks.bench_harness import (
    PersistentCLIPool,
    _resolve_auto_invoke,
    compute_rerank_confidence,
    rerank_backend_available,
    rerank_paths_cross_encoder,
    rerank_paths_llm,
)
from benchmarks.harness.records import benchmark_llm_env_enabled
from benchmarks.keys import (
    BENCHMARK,
    CLI_ARGV,
    DEFAULT_RERANK_MODEL,
    EXCERPT_HEAD_TAIL,
    INVOKE,
    INVOKE_AUTO,
    INVOKE_CLAUDE_CLI,
    MAX_CHARS,
    MAX_PICKS,
    MODEL,
    PERSISTENT_CLI_POOL,
    RERANK_LLM,
    TRUTHY_ENV_VALUES,
)
from benchmarks.lme_run.options import Question, QuestionRun, RerankDecision, SerialCliPool

MIN_CANDIDATES = 5


def _argv_list(rl: dict[str, Any]) -> list[str] | None:
    cli_argv = rl.get(CLI_ARGV)
    return [str(x) for x in cli_argv] if isinstance(cli_argv, list) else None


def _raw_argv(rl: dict[str, Any]) -> list[Any] | None:
    cli_argv = rl.get(CLI_ARGV)
    return cli_argv if isinstance(cli_argv, list) else None


def decide_rerank(settings: dict[str, Any], question: Question, paths: list[str]) -> RerankDecision:
    """Resolve the backend and decide whether this question gets an LLM rerank."""
    rl = settings.get(RERANK_LLM) or {}
    api_key = os.environ.get(str(rl.get("api_key_env", "ANTHROPIC_API_KEY")), "")
    invoke = str(rl.get(INVOKE, INVOKE_AUTO)).strip().lower()
    if invoke == INVOKE_AUTO:
        resolved = _resolve_auto_invoke(api_key)
        if resolved:
            invoke = resolved
    env_on = benchmark_llm_env_enabled()
    can_run = rerank_backend_available(invoke, api_key=api_key, cli_argv=_raw_argv(rl))
    want_llm = (
        bool(rl.get("enabled"))
        or (bool(rl.get("benchmark_auto", False)) and can_run)
        or (env_on and can_run)
    )
    decision = RerankDecision(
        rl=rl,
        invoke=invoke,
        api_key=api_key,
        env_on=env_on,
        can_run=can_run,
        want_llm=want_llm,
        llm_invoked=bool(want_llm and can_run),
    )
    _apply_adaptive_skip(decision, question, paths)
    if decision.llm_invoked:
        cap = int(rl.get("max_candidates", 80))
        decision.max_candidates_used = min(cap, max(len(paths), MIN_CANDIDATES))
    return decision


def _apply_adaptive_skip(decision: RerankDecision, question: Question, paths: list[str]) -> None:
    rl = decision.rl
    invoke_when = str(rl.get("invoke_when", "always")).strip().lower()
    if not (decision.llm_invoked and invoke_when == "adaptive"):
        return
    score = compute_rerank_confidence(
        question.question,
        paths,
        question.bench_root,
        head=int(rl.get("adaptive_head", 5)),
        lookback=int(rl.get("adaptive_lookback", 24)),
        tail_margin=float(rl.get("adaptive_tail_margin", 0.12)),
        min_head_lex=float(rl.get("adaptive_min_head_lex", 3.5)),
        max_chars=int(rl.get("adaptive_max_chars", 12000)),
    )
    decision.confidence_score = score
    if score >= float(rl.get("adaptive_confidence_threshold", 0.5)):
        decision.llm_invoked = False
        decision.adaptive_skip = True


def _llm_options(run: QuestionRun) -> dict[str, Any]:
    llm, rl = run.llm, run.llm.rl
    return {
        "api_key": llm.api_key,
        "invoke": llm.invoke,
        "model": rl.get(MODEL, DEFAULT_RERANK_MODEL),
        "max_chars": int(rl.get(MAX_CHARS, 3600)),
        "max_candidates": llm.max_candidates_used,
        "max_picks": int(rl.get(MAX_PICKS, 5)),
        "excerpt_mode": str(rl.get("excerpt_mode", EXCERPT_HEAD_TAIL)),
        "cli_argv": _argv_list(rl),
        "cli_timeout_s": int(rl.get("cli_timeout_s", 180)),
        "fuse_original_rrf": bool(rl.get("fuse_original_rrf", True)),
        "fuse_original_weight": float(rl.get("fuse_original_weight", 0.35)),
        "fuse_rrf_k": int(rl.get("fuse_rrf_k", 60)),
        "session_dedup": bool(rl.get("session_dedup", False)),
        "path_to_sid": run.question.path_to_sid,
    }


def _debug_decision(cfg_run: dict[str, Any], run: QuestionRun) -> None:
    enabled = bool((cfg_run.get(BENCHMARK) or {}).get("debug_rerank")) or (
        str(os.environ.get("LLM_WIKI_BENCHMARK_DEBUG_RERANK", "")).lower() in TRUTHY_ENV_VALUES
    )
    if not enabled:
        return
    llm = run.llm
    deferred = " deferred_parallel=1" if run.deferred_parallel_rerank else ""
    print(
        f"[benchmark.debug_rerank] qid={run.question.qid} invoke={llm.invoke} "
        f"want_llm={llm.want_llm} can_run={llm.can_run} paths_pre={len(run.paths_before_llm)} "
        f"max_cand={llm.max_candidates_used}{deferred}",
        file=sys.stderr,
    )


def rerank_inline(
    cfg_run: dict[str, Any], run: QuestionRun, pool: SerialCliPool, *, parallel: bool
) -> None:
    """Rerank now, or mark the question for the parallel pass."""
    llm = run.llm
    if not llm.llm_invoked:
        return
    if llm.invoke == "cross_encoder":
        run.paths = _cross_encode(run.question.question, run.paths, run.question.bench_root, llm)
        return
    run.deferred_parallel_rerank = parallel
    _debug_decision(cfg_run, run)
    if parallel:
        return
    options = _llm_options(run)
    options[PERSISTENT_CLI_POOL] = pool.get(llm.invoke, options["cli_argv"])
    run.paths = rerank_paths_llm(
        run.question.question, run.paths, run.question.bench_root, **options
    )


def _cross_encode(
    question: str, paths: list[str], bench_root: Path, llm: RerankDecision
) -> list[str]:
    rl = llm.rl
    return rerank_paths_cross_encoder(
        question,
        paths,
        bench_root,
        model_name=str(rl.get("cross_encoder_model", "mixedbread-ai/mxbai-rerank-large-v1")),
        max_candidates=llm.max_candidates_used,
        max_chars=int(rl.get(MAX_CHARS, 10000)),
        top_k=int(rl.get(MAX_PICKS, 10)),
    )


def _parallel_pool(
    settings: dict[str, Any], pending: list[QuestionRun]
) -> PersistentCLIPool | None:
    if not (pending and bool(settings.get(PERSISTENT_CLI_POOL, False))):
        return None
    first = pending[0].llm
    if str(first.invoke).strip().lower() != INVOKE_CLAUDE_CLI:
        return None
    return PersistentCLIPool(
        int(settings.get("persistent_pool_size", 4)),
        invoke=INVOKE_CLAUDE_CLI,
        cli_argv=_raw_argv(first.rl),
    )


def rerank_deferred(settings: dict[str, Any], runs: list[QuestionRun], workers: int) -> None:
    """Run the reranks postponed for parallel execution."""
    pending = [r for r in runs if r.deferred_parallel_rerank]
    pool = _parallel_pool(settings, pending)

    def _rerank_one(run: QuestionRun) -> list[str]:
        return rerank_paths_llm(
            run.question.question,
            run.paths_before_llm,
            run.question.bench_root,
            **_llm_options(run),
            persistent_cli_pool=pool,
        )

    try:
        if pending:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
                new_paths = list(ex.map(_rerank_one, pending))
            for run, paths in zip(pending, new_paths, strict=False):
                run.paths = paths
    finally:
        if pool is not None:
            pool.close()

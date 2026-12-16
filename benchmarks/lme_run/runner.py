"""Run retrieval over every LME question."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

from lib.compressors import Compressor, get_compressor
from lib.config_loader import deep_merge

from benchmarks.bench_harness import config_hash, ensure_vault_config, write_benchmark_vault
from benchmarks.keys import (
    BACKEND,
    BENCHMARK,
    CONFIG_HASH,
    ELAPSED_S,
    FAILURES,
    FTS5_BACKEND,
    HAYSTACK_SESSIONS,
    HYBRID_BACKEND,
    QUESTION,
    QUESTION_ID,
    RERANK_LLM,
    SEARCH,
    SUITE,
    SUITE_LME,
    SUMMARY,
)
from benchmarks.lme_run.dataset import _load_lme_data
from benchmarks.lme_run.options import Question, QuestionRun, RunOptions, SerialCliPool
from benchmarks.lme_run.rerank import decide_rerank, rerank_deferred, rerank_inline
from benchmarks.lme_run.retrieval import QuestionIndex
from benchmarks.lme_run.scoring import Tally


class _Run:
    """Vault layout and settings shared by every question."""

    def __init__(self, vault: Path, cfg: dict, opts: RunOptions) -> None:
        self.opts = opts
        self.parent = vault / ".benchmark_run"
        if self.parent.exists():
            shutil.rmtree(self.parent)
        self.parent.mkdir(parents=True)
        self.cfg = deep_merge(cfg, {})
        self.cfg["mcp"] = {
            **(self.cfg.get("mcp") or {}),
            "search_backend": opts.backend if opts.backend != HYBRID_BACKEND else FTS5_BACKEND,
        }
        ensure_vault_config(self.parent, self.cfg)
        search = (self.cfg.get(BENCHMARK) or {}).get(SEARCH) or {}
        self.rerank_settings: dict[str, Any] = search.get(RERANK_LLM) or {}
        self.workers = max(1, int(self.rerank_settings.get("parallel_workers", 1)))
        self.compressor: Compressor = get_compressor(opts.compressor_name, self.cfg)

    def _question_root(self, idx: int) -> Path:
        parallel = self.workers > 1
        bench_root = self.parent / f"q_{idx:05d}" if parallel else self.parent
        if parallel:
            bench_root.mkdir(parents=True)
        bench_raw = bench_root / "raw" / "bench"
        if not parallel and bench_raw.exists():
            shutil.rmtree(bench_raw)
        return bench_root

    def _build_question(self, idx: int, entry: dict[str, Any]) -> Question:
        bench_root = self._question_root(idx)
        sessions = entry[HAYSTACK_SESSIONS]
        session_ids = entry["haystack_session_ids"]
        dates = entry["haystack_dates"]
        text = entry[QUESTION]
        gold = set(entry["answer_session_ids"])
        qid = entry.get(QUESTION_ID, str(idx))
        path_to_sid = write_benchmark_vault(
            bench_root,
            self.cfg,
            sessions=sessions,
            session_ids=session_ids,
            dates=dates,
            compressor=self.compressor,
        )
        return Question(
            idx=idx,
            entry=entry,
            bench_root=bench_root,
            path_to_sid=path_to_sid,
            corpus_sids=list(session_ids),
            sessions=sessions,
            question=text,
            gold=gold,
            qid=qid,
        )

    def retrieve(self, idx: int, entry: dict[str, Any], pool: SerialCliPool) -> QuestionRun:
        question = self._build_question(idx, entry)
        index = QuestionIndex(
            question.bench_root,
            self.cfg,
            question.path_to_sid,
            backend=self.opts.backend,
            reindex=self.opts.reindex,
        )
        n_fetch = index.fetch_count(self.opts.top_k, len(question.corpus_sids))
        paths = index.retrieve(question.question, n_fetch)
        run = QuestionRun(
            question=question,
            llm=decide_rerank(index.settings, question, list(paths)),
            paths_before_llm=list(paths),
            paths=paths,
            n_fetch=n_fetch,
        )
        rerank_inline(self.cfg, run, pool, parallel=self.workers > 1)
        return run


def run_lme(data_path: Path | list[dict], vault: Path, cfg: dict, **options: Any) -> dict:
    """
    Retrieve and score every question; returns ``{"summary": ..., "failures": [...]}``.

    Options: ``backend``, ``compressor_name`` (required), ``limit``, ``top_k``, ``reindex``.
    """
    opts = RunOptions(**options)
    data = _load_lme_data(data_path)
    if opts.limit > 0:
        data = data[: opts.limit]

    run = _Run(vault, cfg, opts)
    tally = Tally(run.compressor)
    t0 = time.monotonic()
    rows: list[QuestionRun] = []
    pool = SerialCliPool(run.rerank_settings, run.workers)
    try:
        for idx, entry in enumerate(data):
            row = run.retrieve(idx, entry, pool)
            tally.note_decision(row)
            rows.append(row)
    finally:
        pool.close()

    rerank_deferred(run.rerank_settings, rows, run.workers)
    for row in rows:
        tally.add(row)

    elapsed = time.monotonic() - t0
    summary = {
        SUITE: SUITE_LME,
        BACKEND: opts.backend,
        "compressor": opts.compressor_name,
        "questions": len(data),
        ELAPSED_S: round(elapsed, 2),
        CONFIG_HASH: config_hash(run.cfg),
        **tally.scores(),
    }
    return {SUMMARY: summary, FAILURES: tally.failures}

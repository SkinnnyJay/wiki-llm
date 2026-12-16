"""Score the retrieval outcome of each question and summarise the run."""

from __future__ import annotations

from typing import Any

from lib.compressors import Compressor

from benchmarks.bench_harness import RetrievalScorer
from benchmarks.keys import (
    CONTENT,
    FAILURE_BUCKET_COUNTS,
    FAILURES,
    QUESTION,
    QUESTION_ID,
    ROLE,
    ROLE_USER,
)
from benchmarks.lme_run.dataset import paths_to_session_order
from benchmarks.lme_run.failures import _classify_lme_failure, _gold_sid_in_paths
from benchmarks.lme_run.options import QuestionRun

REPORTED_PATHS = 10


class Tally:
    """Scores, misses and rerank statistics accumulated over a run."""

    def __init__(self, compressor: Compressor) -> None:
        self._compressor = compressor
        self._scorer = RetrievalScorer()
        self._ratios: list[float] = []
        self._buckets: dict[str, int] = {"P": 0, "R": 0, "M": 0, "L": 0}
        self._adaptive_skips = 0
        self._confidences: list[float] = []
        self.failures: list[dict] = []

    def note_decision(self, run: QuestionRun) -> None:
        if run.llm.confidence_score is not None:
            self._confidences.append(float(run.llm.confidence_score))
        if run.llm.adaptive_skip:
            self._adaptive_skips += 1

    def add(self, run: QuestionRun) -> None:
        question = run.question
        ordered_sids = paths_to_session_order(run.paths, question.path_to_sid)
        _, _, hit = self._scorer.score(ordered_sids, question.corpus_sids, set(question.gold))
        if not hit:
            self._add_failure(run, ordered_sids)
        self._add_token_ratio(question.sessions)

    def _add_failure(self, run: QuestionRun, ordered_sids: list[str]) -> None:
        question, llm = run.question, run.llm
        before, paths = run.paths_before_llm, run.paths
        gold_in_pool = _gold_sid_in_paths(before, question.gold, question.path_to_sid)
        bucket = _classify_lme_failure(
            question.gold,
            gold_in_pool,
            False,
            want_llm=llm.want_llm,
            can_run=llm.can_run,
            env_on=llm.env_on,
        )
        if bucket:
            self._buckets[bucket] = self._buckets.get(bucket, 0) + 1
        fail_row: dict[str, Any] = {
            QUESTION_ID: question.qid,
            QUESTION: question.question,
            "gold_sessions": list(question.gold),
            "failure_bucket": bucket,
            "gold_in_pool_pre_llm": gold_in_pool,
            "gold_in_paths_slice_n_fetch": _gold_sid_in_paths(
                before[: run.n_fetch], question.gold, question.path_to_sid
            ),
            "llm_want": llm.want_llm,
            "llm_can_run": llm.can_run,
            "llm_invoked": llm.llm_invoked,
            "llm_adaptive_skip": llm.adaptive_skip,
            "llm_rerank_reordered": (before != paths if llm.llm_invoked else None),
            "n_fetch": run.n_fetch,
            "max_candidates_used": llm.max_candidates_used,
            "top_paths": paths[:REPORTED_PATHS],
            "ordered_sessions": ordered_sids[:REPORTED_PATHS],
        }
        if llm.confidence_score is not None:
            fail_row["confidence_score"] = llm.confidence_score
        self.failures.append(fail_row)

    def _add_token_ratio(self, sessions: list[list[dict[str, Any]]]) -> None:
        raw_body = "\n".join(
            "\n".join(t.get(CONTENT, "") for t in sess if t.get(ROLE) == ROLE_USER)
            for sess in sessions
        )
        compressed = self._compressor.compress(raw_body, metadata={})
        stats = self._compressor.stats(raw_body, compressed)
        self._ratios.append(float(stats.get("ratio", 1.0)))

    def scores(self) -> dict[str, Any]:
        confidences = self._confidences
        return {
            **self._scorer.summary(),
            FAILURES: len(self.failures),
            FAILURE_BUCKET_COUNTS: dict(self._buckets),
            "llm_adaptive_skips": self._adaptive_skips,
            "llm_adaptive_confidence_mean": (
                round(sum(confidences) / len(confidences), 4) if confidences else None
            ),
            "token_ratio_mean": round(sum(self._ratios) / max(len(self._ratios), 1), 3),
        }

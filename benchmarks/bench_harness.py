"""Shared benchmark harness: scoring, hybrid fusion, vault layout, metrics.

Scoring lives here; the rest is implemented in ``benchmarks.harness`` and re-exported.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from lib.rank_fusion import reciprocal_rank_fusion

from benchmarks.harness.backends import _resolve_auto_invoke, rerank_backend_available
from benchmarks.harness.cli_pool import (
    MAX_SESSION_LINES,
    MAX_TURN_FIELD_CHARS,
    PersistentCLIPool,
    _claude_stream_json_collect_text,
    _ClaudeStreamWorker,
    _default_rerank_cli_argv,
)
from benchmarks.harness.confidence import (
    adaptive_should_run_llm_rerank,
    compute_rerank_confidence,
)
from benchmarks.harness.cross_encoder import rerank_paths_cross_encoder
from benchmarks.harness.documents import SHORT_WORD_CHARS, _bench_doc_tokens
from benchmarks.harness.fusion import (
    borda_merge_ranks,
    fuse_llm_rerank_with_original,
    reciprocal_rank_fusion_weighted,
)
from benchmarks.harness.lexical import (
    MIN_PATHS_TO_RERANK,
    RERANK_SKIP_MAX_PATHS,
    fuse_paths_rrf_lexical,
    lexical_overlap_score_path,
    refine_head_lexical_overlap,
    rerank_paths_lexical,
)
from benchmarks.harness.prf import _PRF_SKIP, prf_or_rrf_paths, prf_or_rrf_paths_with_and
from benchmarks.harness.records import (
    append_repo_benchmark_runs_jsonl,
    build_benchmark_record_meta,
    config_hash,
    git_sha_short,
    record_benchmark_metrics,
    write_benchmark_run_sidecar,
)
from benchmarks.harness.rerank import rerank_paths_llm
from benchmarks.harness.rerank_text import (
    _excerpt_for_llm_rerank,
    _llm_rerank_prompt,
    _openai_chat_message_text,
    _parse_rerank_doc_indices,
    _strip_rerank_model_output,
)
from benchmarks.harness.search import (
    dual_fts_retrieve_paths,
    get_benchmark_search_fn,
    triple_signal_retrieve_paths,
)
from benchmarks.harness.tfidf import tfidf_corpus_rank_from_tokens, tfidf_corpus_rank_paths
from benchmarks.harness.vault import (
    _sanitize_id,
    build_benchmark_config,
    ensure_vault_config,
    session_markdown_body,
    write_benchmark_vault,
)

HIT_K = 5


def dcg(relevances: list[float], k: int) -> float:
    score = 0.0
    for i, rel in enumerate(relevances[:k]):
        score += rel / math.log2(i + 2)
    return score


def ndcg_at_k(
    rankings: list[int],
    correct_indices: set[int],
    k: int,
) -> float:
    """rankings: corpus indices ordered best-first. correct_indices: gold doc indices."""
    relevances = [1.0 if idx in correct_indices else 0.0 for idx in rankings[:k]]
    ideal = sorted(relevances, reverse=True)
    idcg = dcg(ideal, k)
    if idcg == 0:
        return 0.0
    return dcg(relevances, k) / idcg


def recall_at_k(rankings: list[int], correct_indices: set[int], k: int) -> float:
    top = set(rankings[:k])
    return 1.0 if correct_indices & top else 0.0


@dataclass
class RetrievalScorer:
    """Accumulates recall@k / nDCG@k over the *retrieved* order.

    Unretrieved documents are absent from the ranking, so "ranked last" and
    "not retrieved" are different things and an empty retrieval scores zero.
    """

    ks: tuple[int, ...] = (1, 3, 5, 10)
    recall: dict[int, list[float]] = field(default_factory=dict)
    ndcg: dict[int, list[float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.recall:
            self.recall = {k: [] for k in self.ks}
        if not self.ndcg:
            self.ndcg = {k: [] for k in self.ks}

    @staticmethod
    def rank_indices(ordered_ids: list[str], corpus_ids: list[str]) -> list[int]:
        """Retrieved ids as corpus indices, de-duplicated, order preserved."""
        position = {sid: i for i, sid in enumerate(corpus_ids)}
        out: list[int] = []
        seen: set[int] = set()
        for sid in ordered_ids:
            idx = position.get(sid)
            if idx is not None and idx not in seen:
                seen.add(idx)
                out.append(idx)
        return out

    def score(
        self, ordered_ids: list[str], corpus_ids: list[str], gold_ids: set[str]
    ) -> tuple[list[int], set[int], bool]:
        ranks = self.rank_indices(ordered_ids, corpus_ids)
        gold = {i for i, sid in enumerate(corpus_ids) if sid in gold_ids}
        for k in self.ks:
            self.recall[k].append(recall_at_k(ranks, gold, k))
            self.ndcg[k].append(ndcg_at_k(ranks, gold, k))
        hit = bool(self.recall[HIT_K] and self.recall[HIT_K][-1] > 0)
        return ranks, gold, hit

    def summary(self) -> dict[str, float]:
        def avg(xs: list[float]) -> float:
            return round(sum(xs) / len(xs), 4) if xs else 0.0

        out: dict[str, float] = {}
        for k in self.ks:
            out[f"recall_at_{k}"] = avg(self.recall[k])
        for k in (HIT_K, 10):
            out[f"ndcg_at_{k}"] = avg(self.ndcg[k])
        return out


__all__ = [
    "MAX_SESSION_LINES",
    "MAX_TURN_FIELD_CHARS",
    "MIN_PATHS_TO_RERANK",
    "PersistentCLIPool",
    "RERANK_SKIP_MAX_PATHS",
    "RetrievalScorer",
    "SHORT_WORD_CHARS",
    "_ClaudeStreamWorker",
    "_PRF_SKIP",
    "_bench_doc_tokens",
    "_claude_stream_json_collect_text",
    "_default_rerank_cli_argv",
    "_excerpt_for_llm_rerank",
    "_llm_rerank_prompt",
    "_openai_chat_message_text",
    "_parse_rerank_doc_indices",
    "_resolve_auto_invoke",
    "_sanitize_id",
    "_strip_rerank_model_output",
    "adaptive_should_run_llm_rerank",
    "append_repo_benchmark_runs_jsonl",
    "borda_merge_ranks",
    "build_benchmark_config",
    "build_benchmark_record_meta",
    "compute_rerank_confidence",
    "config_hash",
    "dcg",
    "dual_fts_retrieve_paths",
    "ensure_vault_config",
    "fuse_llm_rerank_with_original",
    "fuse_paths_rrf_lexical",
    "get_benchmark_search_fn",
    "git_sha_short",
    "lexical_overlap_score_path",
    "ndcg_at_k",
    "prf_or_rrf_paths",
    "prf_or_rrf_paths_with_and",
    "recall_at_k",
    "reciprocal_rank_fusion",
    "reciprocal_rank_fusion_weighted",
    "record_benchmark_metrics",
    "refine_head_lexical_overlap",
    "rerank_backend_available",
    "rerank_paths_cross_encoder",
    "rerank_paths_lexical",
    "rerank_paths_llm",
    "session_markdown_body",
    "tfidf_corpus_rank_from_tokens",
    "tfidf_corpus_rank_paths",
    "triple_signal_retrieve_paths",
    "write_benchmark_run_sidecar",
    "write_benchmark_vault",
]

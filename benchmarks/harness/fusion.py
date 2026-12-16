"""Combine several rankings of the same documents."""

from __future__ import annotations

DEFAULT_RRF_K = 60
MAX_ORIGINAL_FUSE_WEIGHT = 2.0


def reciprocal_rank_fusion_weighted(
    weighted_lists: list[tuple[list[str], float]],
    *,
    k: int = DEFAULT_RRF_K,
) -> list[str]:
    """RRF with per-list weights (e.g. down-weight haystack TF-IDF vs BM25 OR)."""
    scores: dict[str, float] = {}
    for rlist, w in weighted_lists:
        if w <= 0:
            continue
        for rank, path in enumerate(rlist):
            scores[path] = scores.get(path, 0.0) + w * (1.0 / (k + rank + 1))
    return sorted(scores.keys(), key=lambda p: -scores[p])


def borda_merge_ranks(*ranked_lists: list[str]) -> list[str]:
    """Combine multiple total orderings by Borda count (higher is better)."""
    if not ranked_lists:
        return []
    scores: dict[str, float] = {}
    for rlist in ranked_lists:
        n = len(rlist)
        for rank, path in enumerate(rlist):
            scores[path] = scores.get(path, 0.0) + float(n - rank)
    paths_set = set()
    for rl in ranked_lists:
        paths_set.update(rl)
    return sorted(paths_set, key=lambda p: -scores.get(p, 0.0))


def fuse_llm_rerank_with_original(
    original_paths: list[str],
    llm_paths: list[str],
    *,
    rrf_k: int = DEFAULT_RRF_K,
    original_weight: float = 0.35,
) -> list[str]:
    """
    Blend LLM ordering with the pre-LLM retrieval order via weighted RRF.
    Stabilizes cases where the LLM reordering hurts BM25/PRF quality.
    """
    if original_weight <= 0 or not original_paths or not llm_paths:
        return llm_paths
    ow = min(float(original_weight), MAX_ORIGINAL_FUSE_WEIGHT)
    return reciprocal_rank_fusion_weighted(
        [(llm_paths, 1.0), (original_paths, ow)],
        k=rrf_k,
    )

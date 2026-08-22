"""Retrieval metrics score the *retrieved* order, not a padded permutation.

Both runners built a full-corpus permutation — retrieved ids first, then every
remaining corpus index appended — so `recall_at_k` returned 1.0 unconditionally
whenever the corpus fit inside k. A retriever that returned *nothing* scored a
perfect 1.0, and the convomem suite (top_k=5 over a single-session fixture) could
not fail. `recall_at_k` also existed in three identical copies.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from benchmarks.bench_harness import RetrievalScorer  # noqa: E402

CORPUS = ["s0", "s1", "s2"]


def test_empty_retrieval_scores_zero() -> None:
    """This returned 1.0 across the board before the padding was removed."""
    s = RetrievalScorer()
    s.score([], CORPUS, {"s0"})
    summary = s.summary()
    assert summary["recall_at_1"] == 0.0
    assert summary["recall_at_5"] == 0.0
    assert summary["ndcg_at_5"] == 0.0


def test_perfect_retrieval_scores_one() -> None:
    s = RetrievalScorer()
    s.score(["s0"], CORPUS, {"s0"})
    assert s.summary()["recall_at_1"] == 1.0


def test_rank_position_is_reflected() -> None:
    s = RetrievalScorer()
    s.score(["s2", "s1", "s0"], CORPUS, {"s0"})
    out = s.summary()
    assert out["recall_at_1"] == 0.0
    assert out["recall_at_3"] == 1.0
    assert out["ndcg_at_5"] == pytest.approx(0.5, abs=0.01)


def test_wrong_documents_only_scores_zero() -> None:
    s = RetrievalScorer()
    s.score(["s1", "s2"], CORPUS, {"s0"})
    assert s.summary()["recall_at_5"] == 0.0


def test_small_corpus_can_still_fail() -> None:
    """A corpus smaller than k must not be an automatic pass."""
    s = RetrievalScorer()
    s.score(["s1"], ["s0", "s1"], {"s0"})
    assert s.summary()["recall_at_10"] == 0.0


def test_unknown_ids_are_ignored_not_padded() -> None:
    s = RetrievalScorer()
    ranks, gold, hit = s.score(["ghost", "s0"], CORPUS, {"s0"})
    assert ranks == [0]
    assert gold == {0}
    assert hit is True


def test_duplicate_ids_counted_once() -> None:
    s = RetrievalScorer()
    ranks, _gold, _hit = s.score(["s1", "s1", "s0"], CORPUS, {"s0"})
    assert ranks == [1, 0]


def test_rank_indices_preserve_retrieved_order() -> None:
    assert RetrievalScorer.rank_indices(["s2", "s0"], CORPUS) == [2, 0]


def test_rank_indices_does_not_pad_to_corpus_size() -> None:
    assert len(RetrievalScorer.rank_indices(["s0"], CORPUS)) == 1


def test_summary_averages_across_questions() -> None:
    s = RetrievalScorer()
    s.score(["s0"], CORPUS, {"s0"})   # hit
    s.score([], CORPUS, {"s0"})       # miss
    assert s.summary()["recall_at_1"] == pytest.approx(0.5)


def test_hit_flag_tracks_recall_at_5() -> None:
    s = RetrievalScorer()
    _r, _g, hit_yes = s.score(["s0"], CORPUS, {"s0"})
    _r, _g, hit_no = s.score([], CORPUS, {"s0"})
    assert hit_yes is True and hit_no is False


def test_only_one_recall_at_k_definition_remains() -> None:
    """It was defined three times: bench_harness, lme_bench, peer_lme."""
    import re

    hits = []
    for name in ("bench_harness.py", "lme_bench.py", "peer_lme.py"):
        src = (REPO / "benchmarks" / name).read_text(encoding="utf-8")
        hits += re.findall(r"^def recall_at_k\w*\(", src, re.M)
    assert len(hits) == 1, f"expected one definition, found {len(hits)}"

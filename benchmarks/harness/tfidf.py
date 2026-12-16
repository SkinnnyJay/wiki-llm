"""TF×IDF ranking of one question's haystack."""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path

from benchmarks.harness.documents import _bench_doc_tokens, lowered_words

TFIDF_MAX_DOC_CHARS = 80000
QUERY_FREQUENCY_WEIGHT = 0.15
BIGRAM_BONUS = 0.85


def _document_frequency(docs_tokens: dict[str, list[str]]) -> dict[str, int]:
    df: dict[str, int] = {}
    for toks in docs_tokens.values():
        for t in set(toks):
            df[t] = df.get(t, 0) + 1
    return df


def tfidf_corpus_rank_from_tokens(
    question: str,
    docs_tokens: dict[str, list[str]],
) -> list[str]:
    """TF×IDF ranking given pre-tokenized haystack bodies (one pass per question)."""
    all_paths = list(docs_tokens.keys())
    if not all_paths:
        return []
    df = _document_frequency(docs_tokens)
    n_docs = len(all_paths)
    q_words = lowered_words(question)
    if not q_words:
        return all_paths
    q_freq = Counter(q_words)
    bigrams = [f"{q_words[i]} {q_words[i + 1]}" for i in range(len(q_words) - 1)]
    scores: dict[str, float] = {}
    for rel, toks in docs_tokens.items():
        tf = Counter(toks)
        s = 0.0
        for term, qw in q_freq.items():
            c = tf.get(term, 0)
            if c == 0:
                continue
            idf = math.log((n_docs + 1) / (df.get(term, 0) + 1)) + 1.0
            tf_w = 1.0 + math.log(c)
            s += tf_w * idf * (1.0 + QUERY_FREQUENCY_WEIGHT * qw)
        low = " ".join(toks)
        for bg in bigrams:
            if bg in low:
                s += BIGRAM_BONUS
        scores[rel] = s
    return sorted(all_paths, key=lambda p: -scores.get(p, 0.0))


def tfidf_corpus_rank_paths(
    question: str,
    path_to_sid: dict[str, str],
    vault: Path,
    *,
    max_chars: int = TFIDF_MAX_DOC_CHARS,
) -> list[str]:
    """
    Rank haystack sessions by TF×IDF using the question terms (haystack = corpus).
    """
    all_paths = list(path_to_sid.keys())
    if not all_paths:
        return []
    docs_tokens = {rel: _bench_doc_tokens(vault, rel, max_chars) for rel in all_paths}
    return tfidf_corpus_rank_from_tokens(question, docs_tokens)

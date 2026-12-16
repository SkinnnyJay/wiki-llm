"""Local cross-encoder reranking (no API calls)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from benchmarks.harness.documents import read_text_or_empty, strip_frontmatter

MIN_CANDIDATES = 5


@dataclass
class _CrossEncoderOptions:
    model_name: str = "mixedbread-ai/mxbai-rerank-large-v1"
    max_candidates: int = 80
    max_chars: int = 10000
    top_k: int = 10


def rerank_paths_cross_encoder(
    question: str,
    paths: list[str],
    vault: Path,
    **options: Any,
) -> list[str]:
    """
    Re-rank candidate paths using a local cross-encoder model (no API calls).
    Requires ``sentence-transformers`` (``pip install sentence-transformers``).
    Falls back to the original order if the dependency is missing.

    Options: ``model_name``, ``max_candidates``, ``max_chars``, ``top_k``.
    """
    opts = _CrossEncoderOptions(**options)
    if not paths:
        return paths
    try:
        from sentence_transformers import CrossEncoder
    except ImportError:
        return paths
    ce = CrossEncoder(opts.model_name)
    n = min(len(paths), max(MIN_CANDIDATES, opts.max_candidates))
    pairs: list[tuple[str, str]] = []
    for rel in paths[:n]:
        raw = strip_frontmatter(read_text_or_empty(vault / rel))
        pairs.append((question, raw.replace("\n", " ").strip()[: opts.max_chars]))
    scores = ce.predict(pairs)
    indexed = sorted(enumerate(scores), key=lambda x: -x[1])
    reranked = [paths[i] for i, _ in indexed[: opts.top_k]]
    seen = set(reranked)
    tail = [p for p in paths if p not in seen]
    return reranked + tail

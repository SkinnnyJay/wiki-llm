"""Read benchmark session documents and split text into words."""

from __future__ import annotations

import re
from pathlib import Path

from benchmarks.keys import ENCODING, ENCODING_ERRORS

SHORT_WORD_CHARS = 2
FRONTMATTER_FENCE = "---"
FRONTMATTER_END = "\n---\n"
MIN_HALF_EXCERPT_CHARS = 400
EXCERPT_JOIN_MARGIN = 40


def read_text_or_empty(path: Path) -> str:
    try:
        return path.read_text(encoding=ENCODING, errors=ENCODING_ERRORS)
    except OSError:
        return ""


def strip_frontmatter(text: str) -> str:
    if text.startswith(FRONTMATTER_FENCE):
        end = text.find(FRONTMATTER_END, len(FRONTMATTER_FENCE))
        if end != -1:
            return text[end + len(FRONTMATTER_END) :]
    return text


def content_words(text: str) -> list[str]:
    """Words long enough to carry meaning for lexical matching."""
    return [w for w in re.findall(r"\w+", text, flags=re.UNICODE) if len(w) > SHORT_WORD_CHARS]


def lowered_words(text: str) -> list[str]:
    return [w.lower() for w in content_words(text)]


def half_excerpt_chars(max_chars: int) -> int:
    """Size of each end when an excerpt keeps both the head and the tail of a document."""
    return max(max_chars // 2 - EXCERPT_JOIN_MARGIN, MIN_HALF_EXCERPT_CHARS)


def _bench_doc_tokens(
    vault: Path,
    rel: str,
    max_chars: int,
    *,
    head_tail: bool = True,
) -> list[str]:
    """
    Tokenize benchmark markdown bodies for TF-IDF / PRF. When ``head_tail`` is True
    and the body exceeds ``max_chars``, take tokens from the start *and* end so
    answers buried late in long chats still contribute (same idea as LLM excerpts).
    """
    body = strip_frontmatter(read_text_or_empty(vault / rel))
    if len(body) <= max_chars or not head_tail:
        chunk = body[:max_chars]
    else:
        half = half_excerpt_chars(max_chars)
        chunk = body[:half] + "\n" + body[-half:]
    return lowered_words(chunk)

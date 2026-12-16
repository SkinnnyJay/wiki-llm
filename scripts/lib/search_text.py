"""Vault markdown walking, frontmatter reading and query construction."""

from __future__ import annotations

import re
from pathlib import Path

SHORT_WORD_CHARS = 2
MIN_PICKED_TERMS = 2

_FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n?", re.DOTALL)


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    m = _FRONTMATTER_RE.match(text)
    if not m:
        return {}, text
    fm: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip().strip("'\"")
    body = text[m.end() :]
    return fm, body


def _title_from(fm: dict[str, str], body: str, path: str) -> str:
    if fm.get("title"):
        return fm["title"]
    heading = re.search(r"^#\s+(.+)$", body, re.MULTILINE)
    if heading:
        return heading.group(1).strip()
    return Path(path).stem


def _tags_for_file(fm: dict[str, str]) -> list[str]:
    raw = fm.get("llm_wiki_tags", "") or fm.get("tags", "")
    raw = raw.strip("[]")
    if not raw:
        return []
    return [t.strip().strip("'\"") for t in raw.split(",") if t.strip()]


def _wing_room_for_file(fm: dict[str, str]) -> tuple[str, str]:
    """Palace-style scope: project/person (wing) and topic (room)."""
    wing = (fm.get("wing") or fm.get("llm_wiki_wing") or "").strip()
    room = (fm.get("room") or fm.get("llm_wiki_room") or "").strip()
    return wing, room


def _fts_quote_token(s: str) -> str:
    return s.replace('"', '""')


_QUERY_STOPWORDS = frozenset(
    {
        "what",
        "when",
        "where",
        "which",
        "who",
        "whom",
        "whose",
        "why",
        "how",
        "did",
        "does",
        "do",
        "are",
        "was",
        "were",
        "is",
        "am",
        "been",
        "being",
        "have",
        "has",
        "had",
        "the",
        "a",
        "an",
        "i",
        "my",
        "me",
        "we",
        "our",
        "us",
        "you",
        "your",
        "he",
        "she",
        "it",
        "its",
        "they",
        "them",
        "their",
        "this",
        "that",
        "these",
        "those",
        "there",
        "here",
        "then",
        "than",
        "with",
        "from",
        "into",
        "about",
        "after",
        "before",
        "during",
        "would",
        "could",
        "should",
        "will",
        "just",
        "also",
        "only",
        "both",
        "some",
        "any",
        "each",
        "every",
        "other",
        "such",
        "same",
        "very",
        "much",
        "too",
        "not",
        "no",
        "yes",
        "or",
        "and",
        "if",
        "as",
        "at",
        "be",
        "by",
        "on",
        "in",
        "of",
        "to",
        "so",
    }
)


def build_fts_and_query(question: str, *, max_terms: int = 4) -> str | None:
    """
    Build a strict AND query from the longest content-like terms (for fusion with
    a broad OR query). Returns None if there are not enough discriminative terms.
    """
    words: list[str] = []
    for w in re.findall(r"\w+", question, flags=re.UNICODE):
        lw = w.lower()
        if len(lw) <= SHORT_WORD_CHARS or lw in _QUERY_STOPWORDS:
            continue
        words.append(lw)
    seen: set[str] = set()
    uniq: list[str] = []
    for w in words:
        if w not in seen:
            seen.add(w)
            uniq.append(w)
    uniq.sort(key=len, reverse=True)
    picked = uniq[:max_terms]
    if len(picked) < MIN_PICKED_TERMS:
        return None
    return " AND ".join(picked)


def prepare_fts5_match_query(raw: str) -> str:
    """
    Build a safe FTS5 MATCH string. Raw user questions often contain punctuation
    (`?`, quotes, etc.) that triggers fts5 syntax errors and yields zero results.
    We tokenize into word/alnum runs and OR them so BM25 can still rank.
    """
    s = re.sub(r"[^\w\u0080-\uFFFF]+", " ", raw, flags=re.UNICODE)
    words = [w for w in s.split() if len(w) > 1][:48]
    if not words:
        return "x"
    if len(words) == 1:
        return words[0]
    return " OR ".join(words)


def _walk_vault_md(vault: Path) -> list[tuple[str, str]]:
    """Return (relative_path, full_text) for every .md in wiki/ and raw/."""
    files: list[tuple[str, str]] = []
    for subdir in ("wiki", "raw"):
        d = vault / subdir
        if not d.is_dir():
            continue
        for md in sorted(d.rglob("*.md")):
            if ".og" in md.parts:
                continue
            try:
                text = md.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            rel = md.relative_to(vault).as_posix()
            files.append((rel, text))
    return files

"""Pluggable text compressors for benchmarks and optional wake-up context (lossy)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Protocol

from lib import config_keys
from lib.choices import COMPACT, EXTRACT, PRUNE, STENO
from lib.compressor_words import _DEFAULT_ABBREV, _STOP_WORDS
from lib.fields import NAME

QUOTE_PAIR_CHARS = 2
MIN_DROPPED_TO_SUMMARIZE = 2
MIN_KEPT_SENTENCES = 3
MIN_KEYWORD_CHARS = 3
MIN_DECISION_SENTENCE_CHARS = 15
SHORT_SENTENCE_CHARS = 120
MIN_SENTENCE_CHARS = 10
SHORT_TEXT_CHARS = 100
PERCENT = 100


class Compressor(Protocol):
    name: str

    def compress(self, text: str, *, metadata: dict[str, Any] | None = None) -> str: ...

    def stats(self, original: str, compressed: str) -> dict[str, Any]: ...


def _token_estimate(text: str) -> int:
    """Rough token count (~1.3 tokens per word)."""
    words = text.split()
    return max(1, int(len(words) * 1.3))


@dataclass
class RawCompressor:
    name: str = "raw"

    def compress(self, text: str, *, metadata: dict[str, Any] | None = None) -> str:
        return text

    def stats(self, original: str, compressed: str) -> dict[str, Any]:
        return {
            "original_tokens_est": _token_estimate(original),
            "compressed_tokens_est": _token_estimate(compressed),
            "ratio": round(_token_estimate(original) / max(_token_estimate(compressed), 1), 3),
        }


@dataclass
class StenoCompressor:
    """Vowel-drop + abbreviation table; preserves quoted strings and code-ish tokens."""

    name: str = STENO
    vowel_drop_min_length: int = 5
    preserve_quoted: bool = True
    custom_abbreviations: dict[str, str] | None = None

    def __post_init__(self) -> None:
        self._abbrev = dict(_DEFAULT_ABBREV)
        if self.custom_abbreviations:
            self._abbrev.update({k.lower(): v for k, v in self.custom_abbreviations.items()})

    def compress(self, text: str, *, metadata: dict[str, Any] | None = None) -> str:
        if self.preserve_quoted:
            parts: list[str] = []
            for chunk in re.split(r'("[^"]*"|\'[^\']*\')', text):
                if len(chunk) >= QUOTE_PAIR_CHARS and chunk[0] in "\"'" and chunk[-1] == chunk[0]:
                    parts.append(chunk)
                else:
                    parts.append(self._compress_plain(chunk))
            return "".join(parts)
        return self._compress_plain(text)

    def _compress_plain(self, s: str) -> str:
        out: list[str] = []
        for word in re.split(r"(\s+)", s):
            if not word.strip() or word.isspace():
                out.append(word)
                continue
            w_clean = re.sub(r"^[^\w]+|[^\w]+$", "", word)
            if not w_clean:
                out.append(word)
                continue
            lower = w_clean.lower()
            if lower in self._abbrev:
                rep = self._abbrev[lower]
                out.append(word.replace(w_clean, rep))
                continue
            if len(w_clean) >= self.vowel_drop_min_length and w_clean.isalpha():
                dropped = "".join(c for c in w_clean if c.lower() not in "aeiou")
                if len(dropped) >= MIN_DROPPED_TO_SUMMARIZE:
                    out.append(word.replace(w_clean, dropped))
                    continue
            out.append(word)
        return "".join(out)

    def stats(self, original: str, compressed: str) -> dict[str, Any]:
        o, c = _token_estimate(original), _token_estimate(compressed)
        return {
            "original_tokens_est": o,
            "compressed_tokens_est": c,
            "ratio": round(o / max(c, 1), 3),
        }


@dataclass
class PruneCompressor:
    """Remove stop words; keep lines with high token density."""

    name: str = PRUNE
    removal_percentile: int = 30

    def compress(self, text: str, *, metadata: dict[str, Any] | None = None) -> str:
        lines = text.splitlines()
        out_lines: list[str] = []
        for line in lines:
            words = re.findall(r"\b[\w'-]+\b", line)
            if not words:
                out_lines.append(line)
                continue
            kept = [w for w in words if w.lower() not in _STOP_WORDS]
            if not kept:
                kept = words[: max(1, len(words) // 2)]
            ratio = len(kept) / max(len(words), 1)
            if (
                ratio >= (PERCENT - self.removal_percentile) / PERCENT
                or len(kept) >= MIN_KEPT_SENTENCES
            ):
                out_lines.append(" ".join(kept))
            elif line.strip():
                out_lines.append(" ".join(words[: max(3, len(words) // 2)]))
        return "\n".join(out_lines) if out_lines else text[:2000]

    def stats(self, original: str, compressed: str) -> dict[str, Any]:
        o, c = _token_estimate(original), _token_estimate(compressed)
        return {
            "original_tokens_est": o,
            "compressed_tokens_est": c,
            "ratio": round(o / max(c, 1), 3),
        }


@dataclass
class ExtractCompressor:
    """AAAK-style: entities + topics + one key sentence."""

    name: str = EXTRACT
    max_entities: int = 5
    max_topics: int = 3

    def compress(self, text: str, *, metadata: dict[str, Any] | None = None) -> str:
        del metadata
        words = re.findall(r"[a-zA-Z][a-zA-Z_-]{2,}", text[:8000])
        freq: dict[str, int] = {}
        for w in words:
            wl = w.lower()
            if wl in _STOP_WORDS or len(wl) < MIN_KEYWORD_CHARS:
                continue
            freq[wl] = freq.get(wl, 0) + 1
        topics = [t for t, _ in sorted(freq.items(), key=lambda x: -x[1])[: self.max_topics]]
        ents: list[str] = []
        for m in re.finditer(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b", text):
            if m.group() not in ents:
                ents.append(m.group())
            if len(ents) >= self.max_entities:
                break
        decision = {"decided", "because", "chose", "instead", "prefer", "use", "using"}
        best = ""
        for sent in re.split(r"[.!?\n]+", text):
            s = sent.strip()
            if len(s) < MIN_DECISION_SENTENCE_CHARS:
                continue
            if any(d in s.lower() for d in decision) or len(s) < SHORT_SENTENCE_CHARS:
                best = s[:200]
                break
        if not best and text.strip():
            best = text.strip().split("\n")[0][:200]
        parts = [
            f"ENT: {','.join(ents)}" if ents else "ENT: ?",
            f"TOP: {'_'.join(topics)}" if topics else "TOP: misc",
            f"KEY: {best}" if best else "",
        ]
        return "\n".join(p for p in parts if p)

    def stats(self, original: str, compressed: str) -> dict[str, Any]:
        o, c = _token_estimate(original), _token_estimate(compressed)
        return {
            "original_tokens_est": o,
            "compressed_tokens_est": c,
            "ratio": round(o / max(c, 1), 3),
        }


@dataclass
class CompactCompressor:
    """Keep high-scoring sentences verbatim."""

    name: str = COMPACT
    keep_percentile: int = 60
    min_sentence_score: float = 0.3

    def compress(self, text: str, *, metadata: dict[str, Any] | None = None) -> str:
        sentences = [
            s.strip() for s in re.split(r"[.!?\n]+", text) if len(s.strip()) > MIN_SENTENCE_CHARS
        ]
        if not sentences:
            return text[:4000]
        scored: list[tuple[float, str]] = []
        decision_words = {
            "decided",
            "because",
            "chose",
            "instead",
            "prefer",
            "important",
            "key",
            "api",
            "database",
            "deploy",
            "use",
            "using",
            NAME,
            "called",
        }
        for s in sentences:
            sl = s.lower()
            score = sum(2 for w in decision_words if w in sl)
            score += min(3, len(re.findall(r"\b\d+\b", s)))
            score += min(5, len(re.findall(r"\b[A-Z][a-z]+\b", s)))
            if len(s) < SHORT_TEXT_CHARS:
                score += 0.5
            scored.append((score, s))
        scored.sort(key=lambda x: -x[0])
        n_keep = max(1, int(len(scored) * self.keep_percentile / 100.0))
        kept = [s for sc, s in scored[:n_keep] if sc >= self.min_sentence_score]
        if not kept:
            kept = [s for _, s in scored[: max(1, n_keep)]]
        return ". ".join(kept) + ("." if kept else "")

    def stats(self, original: str, compressed: str) -> dict[str, Any]:
        o, c = _token_estimate(original), _token_estimate(compressed)
        return {
            "original_tokens_est": o,
            "compressed_tokens_est": c,
            "ratio": round(o / max(c, 1), 3),
        }


def get_compressor(name: str, cfg: dict[str, Any]) -> Compressor:
    b = cfg.get(config_keys.BENCHMARK) or {}
    if name == "raw":
        return RawCompressor()
    if name == STENO:
        st = b.get(STENO) or {}
        return StenoCompressor(
            vowel_drop_min_length=int(st.get("vowel_drop_min_length", 5)),
            preserve_quoted=bool(st.get("preserve_quoted", True)),
            custom_abbreviations=st.get("custom_abbreviations") or {},
        )
    if name == PRUNE:
        pr = b.get(PRUNE) or {}
        return PruneCompressor(removal_percentile=int(pr.get("removal_percentile", 30)))
    if name == EXTRACT:
        ex = b.get(EXTRACT) or {}
        return ExtractCompressor(
            max_entities=int(ex.get("max_entities", 5)),
            max_topics=int(ex.get("max_topics", 3)),
        )
    if name == COMPACT:
        co = b.get(COMPACT) or {}
        return CompactCompressor(
            keep_percentile=int(co.get("keep_percentile", 60)),
            min_sentence_score=float(co.get("min_sentence_score", 0.3)),
        )
    raise ValueError(f"Unknown compressor: {name}")

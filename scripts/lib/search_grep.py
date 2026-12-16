"""Fallback search backend: ripgrep, or a literal scan when it is unavailable."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from lib import choices
from lib.choices import GREP, MEMORY
from lib.fields import PATH, TEXT, TYPE
from lib.layout import MEMORY_REL_PREFIX, RAW_PREFIX, WIKI, WIKI_PREFIX
from lib.search_text import (
    _parse_frontmatter,
    _tags_for_file,
    _title_from,
    _walk_vault_md,
    _wing_room_for_file,
)
from lib.search_types import SearchFilters, SearchResult
from lib.text_formats import DECODE_REPLACE, UTF8


def _rg_match_data(line: str) -> dict[str, Any] | None:
    try:
        obj = json.loads(line)
    except json.JSONDecodeError:
        return None
    if obj.get(TYPE) != "match":
        return None
    return obj["data"]


def _outside_scope(rel: str, scope: str) -> bool:
    if scope == WIKI:
        return not rel.startswith(WIKI_PREFIX)
    if scope == "raw":
        return not rel.startswith(RAW_PREFIX)
    if scope == MEMORY:
        return not rel.startswith(MEMORY_REL_PREFIX)
    return False


def _filtered_result(
    rel: str,
    fm: dict[str, str],
    body: str,
    snippet: str,
    filters: SearchFilters,
) -> SearchResult | None:
    tags = _tags_for_file(fm)
    wn, rm = _wing_room_for_file(fm)
    if filters.tag and filters.tag not in tags:
        return None
    if filters.wing and wn != filters.wing:
        return None
    if filters.room and rm != filters.room:
        return None
    return SearchResult(
        path=rel,
        title=_title_from(fm, body, rel),
        snippet=snippet,
        score=1.0,
        tags=tags,
        wing=wn,
        room=rm,
    )


class GrepSearchBackend:
    def __init__(self, vault: Path):
        self._vault = vault
        self._has_rg = shutil.which("rg") is not None

    def search(self, query: str, **options: Any) -> list[SearchResult]:
        """``options`` are the ``SearchFilters`` fields."""
        filters = SearchFilters(**options)
        if self._has_rg:
            return self._search_rg(query, filters)
        return self._search_re(query, filters)

    def _search_rg(self, query: str, filters: SearchFilters) -> list[SearchResult]:
        dirs = self._scope_dirs(filters.scope)
        if not dirs:
            return []
        cmd = [
            "rg",
            choices.FLAG_JSON,
            "-i",
            "--fixed-strings",
            "-m",
            "3",
            "--max-count",
            str(filters.limit * 3),
            query,
        ]
        cmd.extend(str(d) for d in dirs)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return self._search_re(query, filters)
        return self._results_from_rg(proc.stdout, filters)

    def _results_from_rg(self, stdout: str, filters: SearchFilters) -> list[SearchResult]:
        results: list[SearchResult] = []
        seen: set[str] = set()
        for line in stdout.splitlines():
            data = _rg_match_data(line)
            if data is None:
                continue
            abs_path = data[PATH][TEXT]
            try:
                rel = str(Path(abs_path).relative_to(self._vault))
            except ValueError:
                rel = abs_path
            if rel in seen:
                continue
            seen.add(rel)
            snippet = data["lines"][TEXT].strip()[:200]
            try:
                text = Path(abs_path).read_text(encoding=UTF8, errors=DECODE_REPLACE)
            except OSError:
                text = ""
            fm, body = _parse_frontmatter(text)
            result = _filtered_result(rel, fm, body, snippet, filters)
            if result is None:
                continue
            results.append(result)
            if len(results) >= filters.limit:
                break
        return results

    def _search_re(self, query: str, filters: SearchFilters) -> list[SearchResult]:
        # Literal matching only: caller-controlled regexes could stall the process.
        pattern = re.compile(re.escape(query), re.IGNORECASE)

        results: list[SearchResult] = []
        for rel, text in _walk_vault_md(self._vault):
            if _outside_scope(rel, filters.scope):
                continue
            fm, body = _parse_frontmatter(text)
            m = pattern.search(body)
            if not m:
                continue
            start = max(0, m.start() - 40)
            snippet = body[start : m.end() + 80].replace("\n", " ").strip()
            result = _filtered_result(rel, fm, body, snippet, filters)
            if result is None:
                continue
            results.append(result)
            if len(results) >= filters.limit:
                break
        return results

    def _scope_dirs(self, scope: str) -> list[Path]:
        if scope == WIKI:
            d = self._vault / WIKI
            return [d] if d.is_dir() else []
        if scope == "raw":
            d = self._vault / "raw"
            return [d] if d.is_dir() else []
        if scope == MEMORY:
            d = self._vault / "raw" / MEMORY
            return [d] if d.is_dir() else []
        return [d for d in [self._vault / WIKI, self._vault / "raw"] if d.is_dir()]

    def find_related(self, page_path: str, *, limit: int = 5) -> list[SearchResult]:
        from lib.path_safety import resolve_under

        full = resolve_under(self._vault, page_path)
        if full is None or not full.is_file():
            return []
        text = full.read_text(encoding=UTF8, errors=DECODE_REPLACE)
        fm, body = _parse_frontmatter(text)
        title = _title_from(fm, body, page_path)
        words = re.findall(r"\b[a-zA-Z]{4,}\b", title)[:5]
        if not words:
            return []
        query = "|".join(words)
        return [r for r in self.search(query, limit=limit + 1) if r.path != page_path][:limit]

    def index_status(self) -> dict[str, Any]:
        return {"backend": GREP, "note": "grep backend has no persistent index"}

    def reindex(self) -> dict[str, Any]:
        return {"backend": GREP, "note": "grep backend has no index to rebuild"}

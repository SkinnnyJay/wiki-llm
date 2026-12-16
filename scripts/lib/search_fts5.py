"""SQLite FTS5 search backend."""

from __future__ import annotations

import logging
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from lib.config_loader import resolve_storage_path
from lib.search_settings import (
    _INT32_MAX,
    _INT32_MIN,
    _SQLITE_PERF_DEFAULTS,
    _mapping_or_empty,
    _sanitize_int_pragma,
    _sanitize_journal_mode,
    _sanitize_synchronous,
)
from lib.search_text import (
    SHORT_WORD_CHARS,
    _fts_quote_token,
    _parse_frontmatter,
    _tags_for_file,
    _title_from,
    _walk_vault_md,
    _wing_room_for_file,
    prepare_fts5_match_query,
)
from lib.search_types import SearchFilters, SearchResult

_log = logging.getLogger("llm_wiki.search")

_FTS_SCHEMA_VERSION = "2"
_FTS5_DB_NAME = ".search.sqlite3"

_MATCH_SQL = (
    "SELECT path, title, snippet(pages, 2, '»', '«', '…', 40) AS snip,"
    "       bm25(pages, 1.0, 5.0, 1.0, 2.0) AS score,"
    "       tags, wing, room"
    "  FROM pages WHERE pages MATCH ?"
    "  ORDER BY score"
    "  LIMIT ?"
)


def _scoped_query(fts_query: str, filters: SearchFilters) -> str:
    """Narrow a MATCH expression by tag, palace position and vault area."""
    for column, value in (("tags", filters.tag), ("wing", filters.wing), ("room", filters.room)):
        if value:
            fts_query = f'{column}:"{_fts_quote_token(value)}" AND ({fts_query})'
    if filters.scope == "wiki":
        fts_query = f'path:"wiki/" AND ({fts_query})'
    elif filters.scope == "raw":
        fts_query = f'path:"raw/" AND ({fts_query})'
    elif filters.scope == "memory":
        fts_query = f'path:"raw/memory/" AND ({fts_query})'
    return fts_query


def _result_from_row(row: sqlite3.Row) -> SearchResult:
    return SearchResult(
        path=row["path"],
        title=row["title"],
        snippet=row["snip"] or "",
        score=round(-row["score"], 4),
        tags=[t.strip() for t in (row["tags"] or "").split(",") if t.strip()],
        wing=str(row["wing"] or ""),
        room=str(row["room"] or ""),
    )


class FTS5SearchBackend:
    def __init__(self, vault: Path, cfg: dict[str, Any] | None = None):
        self._vault = vault
        self._cfg = cfg or {}
        self._db_path = resolve_storage_path(vault, self._cfg, "search_db")
        self._load_pragmas()
        self._metrics: Any = None
        # One SQLite connection per OS thread; safe with ThreadingHTTPServer.
        self._conn_local = threading.local()
        self._ensure_table()

    def _load_pragmas(self) -> None:
        performance = _mapping_or_empty(self._cfg.get("performance"))
        perf = _mapping_or_empty(performance.get("sqlite"))
        self._journal_mode = _sanitize_journal_mode(
            perf.get("journal_mode", _SQLITE_PERF_DEFAULTS["journal_mode"])
        )
        self._synchronous = _sanitize_synchronous(
            perf.get("synchronous", _SQLITE_PERF_DEFAULTS["synchronous"])
        )
        self._cache_size = _sanitize_int_pragma(
            perf.get("cache_size", _SQLITE_PERF_DEFAULTS["cache_size"]),
            int(_SQLITE_PERF_DEFAULTS["cache_size"]),
            min_v=_INT32_MIN,
            max_v=_INT32_MAX,
        )
        self._mmap_size = _sanitize_int_pragma(
            perf.get("mmap_size", _SQLITE_PERF_DEFAULTS["mmap_size"]),
            int(_SQLITE_PERF_DEFAULTS["mmap_size"]),
            min_v=0,
            max_v=2**40,
        )
        self._busy_timeout = _sanitize_int_pragma(
            perf.get("busy_timeout", _SQLITE_PERF_DEFAULTS["busy_timeout"]),
            int(_SQLITE_PERF_DEFAULTS["busy_timeout"]),
            min_v=0,
            max_v=_INT32_MAX,
        )

    def _create_connection(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self._db_path))
        conn.row_factory = sqlite3.Row
        conn.execute(f"PRAGMA journal_mode={self._journal_mode}")
        sync = self._synchronous
        conn.execute(f"PRAGMA synchronous={sync}")
        conn.execute(f"PRAGMA cache_size={self._cache_size}")
        conn.execute(f"PRAGMA mmap_size={self._mmap_size}")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute(f"PRAGMA busy_timeout={self._busy_timeout}")
        return conn

    def _get_pooled_connection(self) -> sqlite3.Connection:
        c = getattr(self._conn_local, "conn", None)
        if c is None:
            self._conn_local.conn = self._create_connection()
        return self._conn_local.conn  # type: ignore[union-attr]

    @contextmanager
    def _conn(self):
        """Yield a thread-local connection; commit on success, rollback on error (same as
        sqlite3.Connection CM)."""
        conn = self._get_pooled_connection()
        try:
            yield conn
        except BaseException:
            conn.rollback()
            raise
        else:
            conn.commit()

    def _ensure_table(self) -> None:
        with self._conn() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS meta (  key TEXT PRIMARY KEY, value TEXT)")
            row = conn.execute("SELECT value FROM meta WHERE key = 'fts_schema_version'").fetchone()
            ver = row[0] if row else None
            if ver != _FTS_SCHEMA_VERSION:
                conn.execute("DROP TABLE IF EXISTS pages")
            conn.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS pages USING fts5("
                "  path, title, body, tags, wing, room,"
                "  tokenize='porter unicode61'"
                ")"
            )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('fts_schema_version', ?)",
                (_FTS_SCHEMA_VERSION,),
            )

    def reindex(self) -> dict[str, Any]:
        t0 = time.monotonic()
        files = _walk_vault_md(self._vault)
        rows = []
        for rel, text in files:
            fm, body = _parse_frontmatter(text)
            title = _title_from(fm, body, rel)
            tags = ", ".join(_tags_for_file(fm))
            wn, rm = _wing_room_for_file(fm)
            rows.append((rel, title, body[:50000], tags, wn, rm))
        with self._conn() as conn:
            conn.execute("DELETE FROM pages")
            conn.executemany(
                "INSERT INTO pages (path, title, body, tags, wing, room) VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('file_count', ?)",
                (str(len(files)),),
            )
            import datetime

            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('last_indexed', ?)",
                (datetime.datetime.now().isoformat(),),
            )
        elapsed_ms = round((time.monotonic() - t0) * 1000, 1)
        if self._metrics:
            self._metrics.record("search.reindex_ms", elapsed_ms, meta={"files": len(files)})
        return {
            "indexed": len(files),
            "db": str(self._db_path),
            "elapsed_ms": elapsed_ms,
        }

    def _auto_index_if_empty(self) -> None:
        with self._conn() as conn:
            row = conn.execute("SELECT count(*) FROM pages").fetchone()
            if row[0] == 0:
                self.reindex()

    def search(
        self,
        query: str,
        *,
        sanitize_query: bool = True,
        **options: Any,
    ) -> list[SearchResult]:
        """Run a BM25 query. ``options`` are the ``SearchFilters`` fields."""
        filters = SearchFilters(**options)
        t0 = time.monotonic()
        self._auto_index_if_empty()
        safe = prepare_fts5_match_query(query) if sanitize_query else query.strip()
        results = self._run_match(query, _scoped_query(safe, filters), filters.limit)
        if self._metrics:
            elapsed_ms = round((time.monotonic() - t0) * 1000, 1)
            self._metrics.record(
                "search.query_ms",
                elapsed_ms,
                meta={"query": query[:100], "results": len(results), "scope": filters.scope},
            )
        return results

    def _run_match(self, query: str, fts_query: str, limit: int) -> list[SearchResult]:
        results: list[SearchResult] = []
        try:
            with self._conn() as conn:
                for row in conn.execute(_MATCH_SQL, (fts_query, limit)):
                    results.append(_result_from_row(row))
        except sqlite3.OperationalError as exc:
            _log.warning("FTS5 search failed: %s (query=%r)", exc, query[:100])
        return results

    def find_related(self, page_path: str, *, limit: int = 5) -> list[SearchResult]:
        self._auto_index_if_empty()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT title, tags FROM pages WHERE path = ?", (page_path,)
            ).fetchone()
            if not row:
                return []
            terms = (row["title"] or "") + " " + (row["tags"] or "")
        terms = re.sub(r"[^\w\s]", " ", terms)
        words = [w for w in terms.split() if len(w) > SHORT_WORD_CHARS][:10]
        if not words:
            return []
        fts_query = " OR ".join(words)
        return [r for r in self.search(fts_query, limit=limit + 1) if r.path != page_path][:limit]

    def index_status(self) -> dict[str, Any]:
        info: dict[str, Any] = {"backend": "fts5", "db_path": str(self._db_path)}
        try:
            with self._conn() as conn:
                row = conn.execute("SELECT count(*) FROM pages").fetchone()
                info["indexed_pages"] = row[0]
                for r in conn.execute("SELECT key, value FROM meta"):
                    info[r["key"]] = r["value"]
        except Exception:
            info["indexed_pages"] = 0
        return info

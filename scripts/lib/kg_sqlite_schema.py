"""SQLite schema for the knowledge graph and its in-place migration."""

from __future__ import annotations

import sqlite3


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS entities (
            name TEXT PRIMARY KEY,
            first_seen TEXT NOT NULL
        )
        """
    )
    # fact_key addresses the fact; a partial unique index allows one open version of it,
    # so an invalidated fact can be asserted again.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS triples (
            rowid_pk INTEGER PRIMARY KEY AUTOINCREMENT,
            id TEXT NOT NULL,
            fact_key TEXT NOT NULL,
            s TEXT NOT NULL,
            p TEXT NOT NULL,
            o TEXT NOT NULL,
            valid_from TEXT,
            valid_until TEXT,
            source TEXT
        )
        """
    )
    _migrate_legacy_triples(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_triples_s ON triples(s)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_triples_o ON triples(o)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_triples_valid ON triples(valid_from, valid_until)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_triples_fact ON triples(fact_key)")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_triples_active_fact "
        "ON triples(fact_key) WHERE valid_until IS NULL"
    )


def _migrate_legacy_triples(conn: sqlite3.Connection) -> None:
    """Upgrade a v1 store (``id TEXT PRIMARY KEY``, no ``fact_key``) in place.

    CREATE TABLE IF NOT EXISTS never alters an existing table, so a store
    created before the split keeps the old shape until we rewrite it. The KG is
    derived data, but rebuilding is expensive, so copy rather than drop.
    """
    cols = {r[1] for r in conn.execute("PRAGMA table_info(triples)").fetchall()}
    if not cols or "fact_key" in cols:
        return
    conn.execute("ALTER TABLE triples RENAME TO triples_legacy_v1")
    conn.execute(
        """
        CREATE TABLE triples (
            rowid_pk INTEGER PRIMARY KEY AUTOINCREMENT,
            id TEXT NOT NULL,
            fact_key TEXT NOT NULL,
            s TEXT NOT NULL,
            p TEXT NOT NULL,
            o TEXT NOT NULL,
            valid_from TEXT,
            valid_until TEXT,
            source TEXT
        )
        """
    )
    conn.execute(
        """
        INSERT INTO triples (id, fact_key, s, p, o, valid_from, valid_until, source)
        SELECT id, id, s, p, o, valid_from, valid_until, source FROM triples_legacy_v1
        """
    )
    conn.execute("DROP TABLE triples_legacy_v1")

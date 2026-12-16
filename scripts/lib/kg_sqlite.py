"""SQLite-backed knowledge graph (stdlib sqlite3; temporal validity)."""

from __future__ import annotations

import hashlib
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from lib.choices import SQLITE
from lib.config_keys import KG_SQLITE_DB_KEY
from lib.config_loader import resolve_storage_path
from lib.fields import SOURCE, VALID_FROM, VALID_UNTIL
from lib.kg_sqlite_schema import ensure_schema


def _triple_id(s: str, p: str, o: str) -> str:
    return hashlib.md5(f"{s}|{p}|{o}".encode()).hexdigest()[:12]


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


class SQLiteKG:
    def __init__(self, vault: Path, cfg: dict[str, Any] | None = None):
        self._vault = vault
        self._cfg = cfg or {}
        self._path = resolve_storage_path(vault, self._cfg, KG_SQLITE_DB_KEY)
        self._metrics: Any = None
        self._ensure_schema()

    def _conn(self) -> sqlite3.Connection:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self._path))
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema(self) -> None:
        with self._conn() as conn:
            ensure_schema(conn)

    def add_triple(
        self,
        subject: str,
        predicate: str,
        object_: str,
        *,
        valid_from: str | None = None,
        source: str | None = None,
    ) -> str:
        from lib.entity_aliases import canonicalize_triple
        from lib.kg_ontology import ontology_error

        subject, predicate, object_ = canonicalize_triple(subject, predicate, object_, self._cfg)
        err = ontology_error(predicate, self._cfg)
        if err:
            raise ValueError(err)
        tid = _triple_id(subject, predicate, object_)
        vf = valid_from or _today()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM triples WHERE fact_key = ? AND valid_until IS NULL",
                (tid,),
            ).fetchone()
            if row:
                return tid
            conn.execute(
                """
                INSERT INTO triples (id, fact_key, s, p, o, valid_from, valid_until, source)
                VALUES (?, ?, ?, ?, ?, ?, NULL, ?)
                """,
                (tid, tid, subject, predicate, object_, vf, source),
            )
            for entity in (subject, object_):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO entities (name, first_seen) VALUES (?, ?)
                    """,
                    (entity, vf),
                )
        if self._metrics:
            self._metrics.record(
                "kg.add_triple", 1, meta={"subject": subject, "predicate": predicate}
            )
        return tid

    def query_entity(self, entity: str, *, as_of: str | None = None) -> list[dict[str, Any]]:
        from lib.entity_aliases import canonicalize_entity

        entity = canonicalize_entity(entity, self._cfg)
        t0 = time.monotonic()
        with self._conn() as conn:
            rows = conn.execute(
                (
                    "SELECT id, s, p, o, valid_from, valid_until, source FROM triples WHERE "
                    "s = ? OR o = ?"
                ),
                (entity, entity),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            t = dict(row)
            vf = t.get(VALID_FROM) or ""
            vu = t.get(VALID_UNTIL)
            if as_of:
                if vf and vf > as_of:
                    continue
                if vu and vu <= as_of:
                    continue
            elif vu:
                continue
            results.append(
                {
                    "id": t["id"],
                    "s": t["s"],
                    "p": t["p"],
                    "o": t["o"],
                    "valid_from": vf,
                    "valid_until": vu,
                    "source": t.get(SOURCE),
                }
            )
        if self._metrics:
            elapsed_ms = round((time.monotonic() - t0) * 1000, 1)
            self._metrics.record(
                "kg.query_ms",
                elapsed_ms,
                meta={"entity": entity, "results": len(results)},
            )
        return results

    def invalidate(
        self, subject: str, predicate: str, object_: str, *, ended: str | None = None
    ) -> bool:
        from lib.entity_aliases import canonicalize_triple

        subject, predicate, object_ = canonicalize_triple(subject, predicate, object_, self._cfg)
        tid = _triple_id(subject, predicate, object_)
        end = ended or _today()
        with self._conn() as conn:
            cur = conn.execute(
                "UPDATE triples SET valid_until = ? WHERE fact_key = ? AND valid_until IS NULL",
                (end, tid),
            )
            return cur.rowcount > 0

    def timeline(self, entity: str | None = None) -> list[dict[str, Any]]:
        if entity:
            from lib.entity_aliases import canonicalize_entity

            entity = canonicalize_entity(entity, self._cfg)
        with self._conn() as conn:
            if entity:
                rows = conn.execute(
                    """
                    SELECT id, s, p, o, valid_from, valid_until, source FROM triples
                    WHERE s = ? OR o = ?
                    ORDER BY valid_from, id
                    """,
                    (entity, entity),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, s, p, o, valid_from, valid_until, source FROM triples
                    ORDER BY valid_from, id
                    """
                ).fetchall()
        return [dict(r) for r in rows]

    def stats(self) -> dict[str, Any]:
        with self._conn() as conn:
            total = conn.execute("SELECT count(*) FROM triples").fetchone()[0]
            active = conn.execute(
                "SELECT count(*) FROM triples WHERE valid_until IS NULL"
            ).fetchone()[0]
            n_ent = conn.execute("SELECT count(*) FROM entities").fetchone()[0]
            preds = [r[0] for r in conn.execute("SELECT DISTINCT p FROM triples").fetchall()]
        return {
            "backend": SQLITE,
            "entities": n_ent,
            "triples_total": total,
            "triples_active": active,
            "triples_expired": total - active,
            "predicates": sorted(preds),
            "kg_path": str(self._path),
        }

    def rebuild(self, vault: Path) -> dict[str, Any]:
        """Persist every fact the vault yields. Extraction lives in kg_extract."""
        from lib.kg_extract import iter_vault_facts

        added = 0
        today = _today()

        with self._conn() as conn:
            existing = {
                r[0]
                for r in conn.execute(
                    "SELECT fact_key FROM triples WHERE valid_until IS NULL"
                ).fetchall()
            }
            for fact in iter_vault_facts(vault, self._cfg):
                tid = _triple_id(fact.s, fact.p, fact.o)
                if tid not in existing:
                    conn.execute(
                        """
                        INSERT INTO triples (id, fact_key, s, p, o, valid_from, valid_until, source)
                        VALUES (?, ?, ?, ?, ?, ?, NULL, ?)
                        """,
                        (tid, tid, fact.s, fact.p, fact.o, today, fact.source),
                    )
                    existing.add(tid)
                    added += 1
                for entity in (fact.s, fact.o):
                    conn.execute(
                        "INSERT OR IGNORE INTO entities (name, first_seen) VALUES (?, ?)",
                        (entity, today),
                    )

            total = conn.execute("SELECT count(*) FROM triples").fetchone()[0]
            n_ent = conn.execute("SELECT count(*) FROM entities").fetchone()[0]
        return {"added": added, "total_triples": total, "entities": n_ent}

    def all_triples(self) -> list[dict[str, Any]]:
        return self._all_triples()

    def _all_triples(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, s, p, o, valid_from, valid_until, source FROM triples"
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d[VALID_UNTIL] = d.get(VALID_UNTIL)
            out.append(d)
        return out

    def traverse_bfs(self, start: str, *, max_depth: int = 2) -> list[dict[str, Any]]:
        from lib.kg_graph import traverse_bfs_triples

        return traverse_bfs_triples(self._all_triples(), start, max_depth=max_depth)

    def find_tunnels(self, room: str) -> list[dict[str, Any]]:
        from lib.kg_graph import find_tunnels_triples

        return find_tunnels_triples(self._all_triples(), room)

    def find_connection_path(
        self, a: str, b: str, *, max_depth: int = 12
    ) -> list[dict[str, Any]] | None:
        from lib.kg_graph import shortest_path_triples

        return shortest_path_triples(self._all_triples(), a, b, max_depth=max_depth)

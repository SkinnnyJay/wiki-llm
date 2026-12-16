"""Pluggable knowledge graph: JSON file (default) with Protocol for future SQLite."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Protocol

from lib import config_keys
from lib.choices import JSON_FORMAT, SQLITE
from lib.config_keys import ENABLED, KNOWLEDGE_GRAPH
from lib.fields import ENTITIES, SOURCE, TRIPLES, VALID_FROM, VALID_UNTIL
from lib.kg_json_store import _fact_key_of, _kg_path, _load_kg, _save_kg, _today, _triple_id


class KGBackend(Protocol):
    def add_triple(
        self,
        subject: str,
        predicate: str,
        object_: str,
        *,
        valid_from: str | None = None,
        source: str | None = None,
    ) -> str: ...

    def query_entity(self, entity: str, *, as_of: str | None = None) -> list[dict[str, Any]]: ...

    def invalidate(
        self,
        subject: str,
        predicate: str,
        object_: str,
        *,
        ended: str | None = None,
    ) -> bool: ...

    def timeline(self, entity: str | None = None) -> list[dict[str, Any]]: ...

    def stats(self) -> dict[str, Any]: ...

    def rebuild(self, vault: Path) -> dict[str, Any]: ...

    def all_triples(self) -> list[dict[str, Any]]: ...


def rebuild_knowledge_graph(
    vault: Path, cfg: dict[str, Any], *, backend: KGBackend | None = None
) -> dict[str, Any]:
    """Rebuild the configured graph, returning a disabled marker when unavailable."""
    if not (cfg.get(KNOWLEDGE_GRAPH) or {}).get(ENABLED, True):
        return {"disabled": True}
    return (backend or get_kg_backend(vault, cfg)).rebuild(vault)


class JSONFileKG:
    def __init__(self, vault: Path, cfg: dict[str, Any] | None = None):
        import threading

        self._vault = vault
        self._cfg = cfg or {}
        self._path = _kg_path(vault, self._cfg)
        self._metrics: Any = None
        self._lock = threading.RLock()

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
        with self._lock:
            data = _load_kg(self._path)
            tid = _triple_id(subject, predicate, object_)

            for t in data[TRIPLES]:
                if _fact_key_of(t) == tid and not t.get(VALID_UNTIL):
                    return tid

            triple: dict[str, Any] = {
                "id": tid,
                "fact_key": tid,
                "s": subject,
                "p": predicate,
                "o": object_,
                "valid_from": valid_from or _today(),
            }
            if source:
                triple[SOURCE] = source

            data[TRIPLES].append(triple)

            for entity in (subject, object_):
                if entity not in data[ENTITIES]:
                    data[ENTITIES][entity] = {"first_seen": valid_from or _today()}

            _save_kg(self._path, data)
            if self._metrics:
                self._metrics.record(
                    "kg.add_triple",
                    1,
                    meta={"subject": subject, "predicate": predicate},
                )
            return tid

    def query_entity(self, entity: str, *, as_of: str | None = None) -> list[dict[str, Any]]:
        from lib.entity_aliases import canonicalize_entity

        entity = canonicalize_entity(entity, self._cfg)
        t0 = time.monotonic()
        data = _load_kg(self._path)
        results: list[dict[str, Any]] = []
        for t in data[TRIPLES]:
            if t["s"] != entity and t["o"] != entity:
                continue
            if as_of:
                vf = t.get(VALID_FROM, "")
                vu = t.get(VALID_UNTIL)
                if vf and vf > as_of:
                    continue
                if vu and vu <= as_of:
                    continue
            elif t.get(VALID_UNTIL):
                continue
            results.append(t)
        if self._metrics:
            elapsed_ms = round((time.monotonic() - t0) * 1000, 1)
            self._metrics.record(
                "kg.query_ms",
                elapsed_ms,
                meta={"entity": entity, "results": len(results)},
            )
        return results

    def invalidate(
        self,
        subject: str,
        predicate: str,
        object_: str,
        *,
        ended: str | None = None,
    ) -> bool:
        from lib.entity_aliases import canonicalize_triple

        subject, predicate, object_ = canonicalize_triple(subject, predicate, object_, self._cfg)
        with self._lock:
            data = _load_kg(self._path)
            tid = _triple_id(subject, predicate, object_)
            found = False
            for t in data[TRIPLES]:
                if _fact_key_of(t) == tid and not t.get(VALID_UNTIL):
                    t[VALID_UNTIL] = ended or _today()
                    found = True
            if found:
                _save_kg(self._path, data)
            return found

    def timeline(self, entity: str | None = None) -> list[dict[str, Any]]:
        data = _load_kg(self._path)
        triples = data[TRIPLES]
        if entity:
            from lib.entity_aliases import canonicalize_entity

            entity = canonicalize_entity(entity, self._cfg)
            triples = [t for t in triples if t["s"] == entity or t["o"] == entity]
        return sorted(triples, key=lambda t: t.get(VALID_FROM, ""))

    def stats(self) -> dict[str, Any]:
        data = _load_kg(self._path)
        total = len(data[TRIPLES])
        active = sum(1 for t in data[TRIPLES] if not t.get(VALID_UNTIL))
        predicates: set[str] = set()
        for t in data[TRIPLES]:
            predicates.add(t["p"])
        return {
            "backend": JSON_FORMAT,
            "entities": len(data[ENTITIES]),
            "triples_total": total,
            "triples_active": active,
            "triples_expired": total - active,
            "predicates": sorted(predicates),
            "kg_path": str(self._path),
        }

    def rebuild(self, vault: Path) -> dict[str, Any]:
        """Persist every fact the vault yields. Extraction lives in kg_extract."""
        from lib.kg_extract import iter_vault_facts

        with self._lock:
            data = _load_kg(self._path)
            added = 0
            # Keyed on active facts: an expired row must not block re-assertion.
            existing = {_fact_key_of(t) for t in data[TRIPLES] if not t.get(VALID_UNTIL)}
            today = _today()

            for fact in iter_vault_facts(vault, self._cfg):
                tid = _triple_id(fact.s, fact.p, fact.o)
                if tid not in existing:
                    data[TRIPLES].append(
                        {
                            "id": tid,
                            "fact_key": tid,
                            "s": fact.s,
                            "p": fact.p,
                            "o": fact.o,
                            "valid_from": today,
                            "source": fact.source,
                        }
                    )
                    existing.add(tid)
                    added += 1
                for entity in (fact.s, fact.o):
                    if entity not in data[ENTITIES]:
                        data[ENTITIES][entity] = {"first_seen": today}

            _save_kg(self._path, data)
            return {
                "added": added,
                "total_triples": len(data[TRIPLES]),
                "entities": len(data[ENTITIES]),
            }

    def all_triples(self) -> list[dict[str, Any]]:
        return self._all_triples()

    def _all_triples(self) -> list[dict[str, Any]]:
        data = _load_kg(self._path)
        return list(data[TRIPLES])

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


def get_kg_backend(vault: Path, cfg: dict[str, Any]) -> KGBackend:
    backend_name = (cfg.get(KNOWLEDGE_GRAPH) or {}).get(config_keys.BACKEND, JSON_FORMAT)
    if backend_name == SQLITE:
        try:
            from lib.kg_sqlite import SQLiteKG

            return SQLiteKG(vault, cfg)
        except ImportError:
            pass
    return JSONFileKG(vault, cfg)

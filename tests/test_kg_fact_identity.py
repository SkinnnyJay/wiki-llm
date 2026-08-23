"""Re-asserting an invalidated fact must work identically on both backends.

`_triple_id` is the content hash of (s,p,o). It was also the SQLite PRIMARY KEY,
so an invalidated row kept occupying the key and the next `add_triple` raised
`sqlite3.IntegrityError`. The JSON backend took the opposite path and appended a
second row with the *same* id. `invalidate -> re-add` is the documented correction
workflow (`fact_check_on_add` skips expired rows), and nothing tested it.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from lib.kg_sqlite import SQLiteKG  # noqa: E402
from lib.knowledge_graph import JSONFileKG  # noqa: E402

BACKENDS = [("json", JSONFileKG), ("sqlite", SQLiteKG)]
CFG = {"knowledge_graph": {}}


def _mk(kind, cls, tmp_path: Path):
    vault = tmp_path / kind
    vault.mkdir(parents=True, exist_ok=True)
    return cls(vault, CFG)


@pytest.mark.parametrize("kind,cls", BACKENDS, ids=[b[0] for b in BACKENDS])
def test_reassert_after_invalidate_succeeds(kind, cls, tmp_path: Path) -> None:
    kg = _mk(kind, cls, tmp_path)
    first = kg.add_triple("Alice", "works_at", "Acme", source="a.md")
    assert kg.invalidate("Alice", "works_at", "Acme") is True
    second = kg.add_triple("Alice", "works_at", "Acme", source="b.md")
    assert second == first, "fact key must be stable across versions"

    rows = kg.all_triples()
    assert len(rows) == 2, "history must be kept, not overwritten"
    active = [r for r in rows if not r.get("valid_until")]
    assert len(active) == 1, "exactly one open version per fact"


@pytest.mark.parametrize("kind,cls", BACKENDS, ids=[b[0] for b in BACKENDS])
def test_double_add_of_active_fact_is_idempotent(kind, cls, tmp_path: Path) -> None:
    kg = _mk(kind, cls, tmp_path)
    a = kg.add_triple("X", "uses", "Y")
    b = kg.add_triple("X", "uses", "Y")
    assert a == b
    assert len(kg.all_triples()) == 1


@pytest.mark.parametrize("kind,cls", BACKENDS, ids=[b[0] for b in BACKENDS])
def test_query_returns_one_active_row_after_reassert(kind, cls, tmp_path: Path) -> None:
    kg = _mk(kind, cls, tmp_path)
    kg.add_triple("Alice", "works_at", "Acme")
    kg.invalidate("Alice", "works_at", "Acme")
    kg.add_triple("Alice", "works_at", "Acme")
    active = [r for r in kg.query_entity("Alice") if not r.get("valid_until")]
    assert len(active) == 1


def test_json_store_has_no_duplicate_active_fact_keys(tmp_path: Path) -> None:
    kg = _mk("json", JSONFileKG, tmp_path)
    kg.add_triple("Alice", "works_at", "Acme")
    kg.invalidate("Alice", "works_at", "Acme")
    kg.add_triple("Alice", "works_at", "Acme")
    active = [r for r in kg.all_triples() if not r.get("valid_until")]
    keys = [r.get("fact_key") or r.get("id") for r in active]
    assert len(keys) == len(set(keys))


def test_sqlite_partial_index_forbids_two_open_versions(tmp_path: Path) -> None:
    """The invariant is declared by the schema, not just by imperative checks."""
    kg = _mk("sqlite", SQLiteKG, tmp_path)
    kg.add_triple("Alice", "works_at", "Acme")
    with sqlite3.connect(kg._path) as conn:  # noqa: SLF001 - asserting the schema
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO triples (id, fact_key, s, p, o, valid_from, valid_until, source)"
                " SELECT id, fact_key, s, p, o, valid_from, NULL, source FROM triples"
            )


def test_legacy_v1_store_is_migrated_in_place(tmp_path: Path) -> None:
    """CREATE TABLE IF NOT EXISTS never alters an existing table."""
    vault = tmp_path / "legacy"
    vault.mkdir()
    db = vault / ".kg.sqlite3"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE entities (name TEXT PRIMARY KEY, first_seen TEXT NOT NULL)")
    conn.execute(
        "CREATE TABLE triples (id TEXT PRIMARY KEY, s TEXT NOT NULL, p TEXT NOT NULL,"
        " o TEXT NOT NULL, valid_from TEXT, valid_until TEXT, source TEXT)"
    )
    conn.execute("INSERT INTO triples VALUES ('abc','Alice','works_at','Acme','2026-01-01',NULL,'a.md')")
    conn.execute("INSERT INTO triples VALUES ('def','Bob','works_at','Globex','2026-01-01','2026-02-01','a.md')")
    conn.commit()
    conn.close()

    kg = SQLiteKG(vault, CFG)
    cols = {r[1] for r in sqlite3.connect(db).execute("PRAGMA table_info(triples)")}
    assert "fact_key" in cols and "rowid_pk" in cols
    assert len(kg.all_triples()) == 2, "history preserved through migration"
    tables = {r[0] for r in sqlite3.connect(db).execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "triples_legacy_v1" not in tables

    kg.invalidate("Alice", "works_at", "Acme")
    kg.add_triple("Alice", "works_at", "Acme")
    assert len([r for r in kg.all_triples() if not r.get("valid_until")]) == 2


class TestSharedExtraction:
    """Extraction is backend-independent; only persistence differs.

    `JSONFileKG.rebuild` and `SQLiteKG.rebuild` were the same ~155-line algorithm
    written twice, and had already drifted: the JSON copy registered entities on
    every encounter while the SQLite copy registered them only when the triple was
    new, so `stats()["entities"]` disagreed after a second rebuild of an unchanged
    vault.
    """

    CFG = {"knowledge_graph": {"entity_detection": False}}

    def _seed(self, root: Path) -> Path:
        (root / "wiki").mkdir(parents=True)
        (root / "wiki" / "topic.md").write_text(
            "---\ntags: auth, oauth\n---\n# Topic\n\nSee [[other]] and [[third]].\n",
            encoding="utf-8",
        )
        (root / "wiki" / "other.md").write_text(
            "---\ntags: auth\n---\n# Other\n\nSee [[topic]].\n", encoding="utf-8"
        )
        (root / "wiki" / "third.md").write_text("# Third\n", encoding="utf-8")
        return root

    def test_extractor_yields_the_expected_facts(self, tmp_path: Path) -> None:
        from lib.kg_extract import iter_vault_facts

        v = self._seed(tmp_path / "v")
        facts = {(f.s, f.p, f.o) for f in iter_vault_facts(v, self.CFG)}
        assert ("topic", "tagged", "auth") in facts
        assert ("topic", "links_to", "other") in facts
        assert ("other", "links_to", "topic") in facts

    def test_backends_agree_on_facts_and_entities(self, tmp_path: Path) -> None:
        a = self._seed(tmp_path / "a")
        b = self._seed(tmp_path / "b")
        kj, ks = JSONFileKG(a, self.CFG), SQLiteKG(b, self.CFG)
        kj.rebuild(a)
        ks.rebuild(b)
        fj = {(t["s"], t["p"], t["o"]) for t in kj.all_triples()}
        fs = {(t["s"], t["p"], t["o"]) for t in ks.all_triples()}
        assert fj == fs
        assert kj.stats()["entities"] == ks.stats()["entities"]

    @pytest.mark.parametrize("kind,cls", BACKENDS, ids=[b[0] for b in BACKENDS])
    def test_second_rebuild_adds_nothing(self, kind, cls, tmp_path: Path) -> None:
        v = self._seed(tmp_path / kind)
        kg = cls(v, self.CFG)
        first = kg.rebuild(v)
        entities_after_first = kg.stats()["entities"]
        second = kg.rebuild(v)
        assert first["added"] > 0
        assert second["added"] == 0
        assert kg.stats()["entities"] == entities_after_first

    def test_neither_backend_reimplements_the_walk(self) -> None:
        for name in ("knowledge_graph.py", "kg_sqlite.py"):
            src = (REPO / "scripts" / "lib" / name).read_text(encoding="utf-8")
            assert "_walk_vault_md" not in src, f"{name} still walks the vault itself"
            assert "iter_vault_facts" in src, f"{name} does not use the shared extractor"

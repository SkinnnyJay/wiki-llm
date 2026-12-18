"""Fail-closed corrupt JSON index behavior."""

from __future__ import annotations

from pathlib import Path

import pytest
from lib.json_index import CorruptIndexError, load_json_object
from lib.knowledge_graph import JSONFileKG


def test_quarantine_corrupt_json(tmp_path: Path) -> None:
    p = tmp_path / ".kg.json"
    p.write_text("{not json", encoding="utf-8")
    with pytest.raises(CorruptIndexError):
        load_json_object(p)
    assert not p.exists()
    corrupt = list(tmp_path.glob(".kg.json.corrupt.*"))
    assert len(corrupt) == 1


def test_kg_does_not_wipe_corrupt(tmp_path: Path) -> None:
    vault = tmp_path / "v"
    vault.mkdir()
    kg_path = vault / ".kg.json"
    kg_path.write_text('{"entities":{},"triples":[{"id":"x"}]}', encoding="utf-8")
    kg_path.write_text("CORRUPT{{{", encoding="utf-8")
    kg = JSONFileKG(vault)
    with pytest.raises(CorruptIndexError):
        kg.add_triple("a", "b", "c")
    assert not kg_path.exists() or kg_path.read_text(encoding="utf-8").startswith("CORRUPT")
    assert list(vault.glob(".kg.json.corrupt.*"))


def test_dedup_corrupt_raises(tmp_path: Path) -> None:
    from ingest.dedup import _load_index

    vault = tmp_path / "v"
    (vault / "raw").mkdir(parents=True)
    idx = vault / "raw" / ".hashes.json"
    idx.write_text("not-json", encoding="utf-8")
    with pytest.raises(CorruptIndexError):
        _load_index(vault)
    assert list((vault / "raw").glob(".hashes.json.corrupt.*"))


def test_layers_corrupt_tags_raises(tmp_path: Path) -> None:
    from lib.layers import _load_tags_index

    vault = tmp_path / "v"
    (vault / "raw").mkdir(parents=True)
    (vault / "raw" / ".tags.json").write_text("NOT JSON", encoding="utf-8")
    with pytest.raises(CorruptIndexError):
        _load_tags_index(vault)
    assert list((vault / "raw").glob(".tags.json.corrupt.*"))


def test_atomic_write_json_keeps_mode_and_symlink(tmp_path: Path) -> None:
    from lib.json_index import atomic_write_json

    real = tmp_path / "real.json"
    real.write_text("{}")
    real.chmod(0o600)
    link = tmp_path / "link.json"
    link.symlink_to(real)
    atomic_write_json(link, {"a": 1})
    assert link.is_symlink()
    assert real.stat().st_mode & 0o777 == 0o600
    assert '"a": 1' in real.read_text()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["link.json", "real.json"]


def test_atomic_write_json_concurrent_writers(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from lib.json_index import atomic_write_json

    target = tmp_path / "x.json"
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda n: atomic_write_json(target, {"n": n}), range(64)))
    assert target.is_file()


def test_kg_instances_do_not_lose_triples(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    vault = tmp_path / "v"
    vault.mkdir()

    def add(worker: int) -> None:
        kg = JSONFileKG(vault, {})
        for n in range(10):
            kg.add_triple(f"s{worker}", "knows", f"o{n}")

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(add, range(6)))
    assert len(JSONFileKG(vault, {}).all_triples()) == 60


@pytest.mark.parametrize(
    "body",
    [
        '{"entities":{},"triples":[1,"x",null]}',
        '{"entities":{"a":5},"triples":[]}',
    ],
)
def test_kg_non_dict_rows_quarantine(tmp_path: Path, body: str) -> None:
    vault = tmp_path / "v"
    vault.mkdir()
    (vault / ".kg.json").write_text(body, encoding="utf-8")
    with pytest.raises(CorruptIndexError):
        JSONFileKG(vault).add_triple("a", "b", "c")
    assert list(vault.glob(".kg.json.corrupt.*"))

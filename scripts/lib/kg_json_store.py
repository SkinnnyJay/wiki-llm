"""On-disk JSON form of the knowledge graph and the keys that identify facts."""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Any

from lib.config_loader import resolve_storage_path

_KG_FILENAME = ".kg.json"


def _kg_path(vault: Path, cfg: dict[str, Any] | None = None) -> Path:
    if cfg:
        return resolve_storage_path(vault, cfg, "kg_db")
    return vault / _KG_FILENAME


def _load_kg(path: Path) -> dict[str, Any]:
    from lib.json_index import CorruptIndexError, load_json_object

    if not path.exists():
        return {"entities": {}, "triples": []}
    try:
        data = load_json_object(path, default_if_missing={"entities": {}, "triples": []})
    except CorruptIndexError:
        raise
    if "entities" not in data:
        data["entities"] = {}
    if "triples" not in data:
        data["triples"] = []
    if not isinstance(data["entities"], dict) or not isinstance(data["triples"], list):
        from lib.json_index import CorruptIndexError as CIE
        from lib.json_index import quarantine_corrupt

        quarantine_corrupt(path, ValueError("invalid kg shape"))
        raise CIE(path, "invalid kg shape")
    return data


def _save_kg(path: Path, data: dict[str, Any]) -> None:
    from lib.json_index import atomic_write_json

    atomic_write_json(path, data)


def _triple_id(s: str, p: str, o: str) -> str:
    raw = f"{s}|{p}|{o}"
    return hashlib.md5(raw.encode()).hexdigest()[:12]


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _fact_key_of(triple: dict[str, Any]) -> str:
    """Fact key for a stored row, back-filling rows that lack one.

    `fact_key` addresses the fact; `id` stays for callers that echo it.
    """
    key = triple.get("fact_key")
    if isinstance(key, str) and key:
        return key
    return str(triple.get("id") or "")

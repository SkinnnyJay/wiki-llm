"""Load and merge llm-wiki/config.json with defaults."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from lib.config_defaults import DEFAULTS
from lib.config_keys import (
    CHROMADB_DIR_KEY,
    KG_DB_KEY,
    KG_SQLITE_DB_KEY,
    METRICS_DB_KEY,
    SEARCH_DB_KEY,
)
from lib.config_types import StorageKey, storage_paths
from lib.layout import CONFIG_FILE
from lib.text_formats import UTF8


def deep_merge(base: dict, extra: dict) -> dict:
    out = deepcopy(base)
    for k, v in extra.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = deepcopy(v)
    return out


def merge_missing_defaults(config: dict[str, Any]) -> list[str]:
    """Add missing DEFAULTS keys in place without changing configured values.

    Returns leaf dotted paths for newly inserted values (nested dict defaults
    expand to their leaf keys).
    """
    added: list[str] = []

    def _leaf_paths(default: Any, prefix: str) -> list[str]:
        if isinstance(default, dict):
            out: list[str] = []
            for key, value in default.items():
                out.extend(_leaf_paths(value, f"{prefix}.{key}"))
            return out or [prefix]
        return [prefix]

    def visit(current: dict[str, Any], defaults: dict[str, Any], prefix: str = "") -> None:
        for key, default in defaults.items():
            path = f"{prefix}.{key}" if prefix else key
            if key not in current:
                current[key] = deepcopy(default)
                added.extend(_leaf_paths(default, path))
            elif isinstance(default, dict) and isinstance(current[key], dict):
                visit(current[key], default, path)

    visit(config, DEFAULTS)
    return added


def load_config(vault: Path) -> dict[str, Any]:
    path = vault / CONFIG_FILE
    if not path.is_file():
        return deepcopy(DEFAULTS)
    with path.open(encoding=UTF8) as f:
        data: object = json.load(f)  # pyright: ignore[reportAny] -- validated below
    if not isinstance(data, dict):
        return deepcopy(DEFAULTS)
    return deep_merge(DEFAULTS, data)


def resolve_storage_path(vault: Path, cfg: dict[str, Any], key: StorageKey) -> Path:
    """Resolve a storage path from config. Relative paths anchor to vault root.

    Paths must stay under the vault (absolute outside-vault paths raise ValueError).
    """
    from lib.path_safety import resolve_under

    storage = storage_paths(cfg)
    defaults = dict(DEFAULTS.get("storage") or {})
    raw = storage.get(key, defaults.get(key))
    if raw is None:
        raw = defaults.get(key)
    rel = str(raw or "").strip() or str(defaults.get(key) or key)
    resolved = resolve_under(vault, rel)
    if resolved is None:
        raise ValueError(f"storage.{key} escapes vault ({rel!r}); use a vault-relative path")
    return resolved


def storage_warnings(vault: Path, cfg: dict[str, Any]) -> list[str]:
    """Return warnings for storage paths that cannot be resolved under the vault."""
    out: list[str] = []
    for key in (SEARCH_DB_KEY, KG_DB_KEY, KG_SQLITE_DB_KEY, CHROMADB_DIR_KEY, METRICS_DB_KEY):
        try:
            resolve_storage_path(vault, cfg, key)  # type: ignore[arg-type]
        except ValueError as e:
            out.append(str(e))
    return out


def save_config(vault: Path, cfg: dict[str, Any]) -> None:
    vault.mkdir(parents=True, exist_ok=True)
    path = vault / CONFIG_FILE
    with path.open("w", encoding=UTF8) as f:
        json.dump(cfg, f, indent=2)
        f.write("\n")

"""Resolve vault directory (contains config.json, raw/, wiki/)."""

from __future__ import annotations

import os
from pathlib import Path

from lib.environment import VAULT_ENV
from lib.layout import CONFIG_FILE, PLUGIN_NAME, WIKI


def resolve_vault(cwd: Path | None = None, override: str | None = None) -> Path:
    if override:
        return Path(override).resolve()
    env = os.environ.get(VAULT_ENV)
    if env:
        return Path(env).resolve()
    base = (cwd or Path.cwd()).resolve()
    candidate = base / PLUGIN_NAME
    if (candidate / CONFIG_FILE).is_file():
        return candidate
    if (base / CONFIG_FILE).is_file() and (base / WIKI).is_dir():
        return base
    return candidate


def plugin_root() -> Path:
    root = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if root:
        return Path(root).resolve()
    return Path(__file__).resolve().parents[2]


def raw_destination(vault: Path, relative: Path | str) -> Path:
    """
    Resolve vault/raw/<relative>, ensuring the result stays under raw/.
    Rejects absolute paths and .. sequences that escape raw/.
    """
    from lib.path_safety import resolve_under

    rel = Path(relative)
    if rel.is_absolute():
        raise SystemExit(
            "--out must be a relative path under llm-wiki/raw/ (absolute paths are not allowed)"
        )
    raw_root = (vault / "raw").resolve()
    if not raw_root.is_relative_to(vault.resolve()):
        raise SystemExit(f"raw/ is a symlink that leaves the vault ({raw_root}); nothing written")
    raw_root.mkdir(parents=True, exist_ok=True)
    dest = resolve_under(raw_root, rel, allow_absolute=False)
    if dest is None:
        raise SystemExit(f"Output path escapes raw/: {rel.as_posix()}")
    return dest

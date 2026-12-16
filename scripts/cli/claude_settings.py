"""API keys kept in the user-owned ``~/.claude/settings.json``."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import cast

from lib.json_index import atomic_write_json

from cli import defaults


def _claude_settings_path() -> Path:
    return Path.home() / ".claude" / "settings.json"


def _read_claude_settings() -> dict[str, object]:
    """Read the user-owned Claude settings file without silently replacing corruption."""
    p = _claude_settings_path()
    if not p.exists():
        return {}
    try:
        decoded = cast(object, json.loads(p.read_text(encoding=defaults.ENCODING)))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid Claude settings JSON: {exc}") from exc
    if not isinstance(decoded, dict):
        raise ValueError("Claude settings JSON root must be an object")
    return cast(dict[str, object], decoded)


def _write_claude_settings(data: dict[str, object]) -> None:
    p = _claude_settings_path()
    atomic_write_json(p, data)


def _settings_env(data: dict[str, object]) -> dict[str, object]:
    """Return the writable settings env map, rejecting conflicting user data."""
    existing = data.get("env")
    if existing is None:
        env: dict[str, object] = {}
        data["env"] = env
        return env
    if not isinstance(existing, dict):
        raise ValueError("Claude settings env must be an object")
    return cast(dict[str, object], existing)


def _set_integration_key(env_var: str, key_value: str) -> None:
    """Persist an API key in ~/.claude/settings.json env block."""
    data = _read_claude_settings()
    _settings_env(data)[env_var] = key_value
    _write_claude_settings(data)
    os.environ[env_var] = key_value

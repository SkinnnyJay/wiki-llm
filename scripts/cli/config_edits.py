"""Edits to a loaded config.json mapping."""

from __future__ import annotations

from typing import Any

from cli import keys


def set_enabled(cfg: dict[str, Any], section: str, enabled: bool) -> None:
    cfg.setdefault(section, {})[keys.ENABLED] = enabled

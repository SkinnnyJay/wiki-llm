"""Load integration slices from vault config."""

from __future__ import annotations

from typing import Any


def integration_enabled(cfg: dict[str, Any], adapter_id: str) -> bool:
    """An adapter absent from `integrations` is enabled; present-and-unset is too."""
    integrations = cfg.get("integrations") or {}
    entry = integrations.get(adapter_id)
    if not isinstance(entry, dict):
        return True
    return bool(entry.get("enabled", True))


def integration_config(cfg: dict[str, Any], adapter_id: str) -> dict[str, Any]:
    """Adapter-owned defaults, overlaid by the vault's ``integrations.<id>`` slice.

    Adapters used to re-default every value inline (``slice_.get("api_key_env") or
    "BRAVE_SEARCH_API_KEY"``), so the same fact lived in the class *and* in each
    read site. Merging here makes the class the single source and leaves the read
    sites as plain lookups.
    """
    from ingest.registry import adapter_map

    cls = adapter_map().get(adapter_id)
    merged: dict[str, Any] = {}
    if cls is not None:
        if cls.META.api_key_env:
            merged["api_key_env"] = cls.META.api_key_env
        merged.update(cls.CONFIG_SCHEMA)
    integrations = cfg.get("integrations") or {}
    user = integrations.get(adapter_id)
    if isinstance(user, dict):
        merged.update(user)
    return merged

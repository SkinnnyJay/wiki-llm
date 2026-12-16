"""Load integration slices from vault config."""

from __future__ import annotations

from typing import Any

from ingest.constants import API_KEY_ENV_KEY, ENABLED_KEY, INTEGRATIONS_KEY


def integration_enabled(cfg: dict[str, Any], adapter_id: str) -> bool:
    """An adapter absent from `integrations` is enabled; present-and-unset is too."""
    integrations = cfg.get(INTEGRATIONS_KEY) or {}
    entry = integrations.get(adapter_id)
    if not isinstance(entry, dict):
        return True
    return bool(entry.get(ENABLED_KEY, True))


def api_key_env_name(cfg_slice: dict[str, Any], default: str) -> str:
    """The environment variable an integration reads its key from."""
    return cfg_slice.get(API_KEY_ENV_KEY) or default


def integration_config(cfg: dict[str, Any], adapter_id: str) -> dict[str, Any]:
    """Adapter-owned defaults, overlaid by the vault's ``integrations.<id>`` slice."""
    from ingest.registry import adapter_map

    cls = adapter_map().get(adapter_id)
    merged: dict[str, Any] = {}
    if cls is not None:
        if cls.META.api_key_env:
            merged[API_KEY_ENV_KEY] = cls.META.api_key_env
        merged.update(cls.CONFIG_SCHEMA)
    integrations = cfg.get(INTEGRATIONS_KEY) or {}
    user = integrations.get(adapter_id)
    if isinstance(user, dict):
        merged.update(user)
    return merged

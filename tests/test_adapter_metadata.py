"""Adapter metadata has exactly one owner: the adapter class.

`CONFIG_SCHEMA` used to carry `api_key_env`/`notes`/`requires` that nothing read,
while `scripts/cli/core_commands.py` kept `_INTEGRATION_ENV` and
`_INTEGRATION_HINT` as a hand-maintained shadow copy. They drifted: `pdf`
declared ANTHROPIC_API_KEY but was absent from the CLI map (so
`integrations set-key pdf` returned 1), `playwright` had a hint but no env entry,
and every vault shipped an `integrations.annas_archive` block for an adapter that
does not exist.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from cli.core_commands import _adapters_needing_keys, _integration_env  # noqa: E402
from ingest.base import AdapterMeta  # noqa: E402
from ingest.config import integration_config  # noqa: E402
from ingest.registry import adapter_map  # noqa: E402

ADAPTER_IDS = sorted(adapter_map())
VAULT_CONFIGS = [
    REPO / "templates" / "llm-wiki" / "config.json",
    REPO / "examples" / "minimal-vault" / "config.json",
]


@pytest.mark.parametrize("adapter_id", ADAPTER_IDS)
def test_every_adapter_declares_typed_metadata(adapter_id: str) -> None:
    meta = adapter_map()[adapter_id].META
    assert isinstance(meta, AdapterMeta)
    assert meta.api_key_env is None or meta.api_key_env.isupper()
    assert isinstance(meta.requires, tuple)


@pytest.mark.parametrize("adapter_id", ADAPTER_IDS)
def test_cli_resolves_the_same_env_var_the_adapter_declares(adapter_id: str) -> None:
    """This is the assertion that `pdf` used to fail."""
    assert _integration_env(adapter_id) == adapter_map()[adapter_id].META.api_key_env


def test_set_key_is_available_for_every_adapter_that_needs_one() -> None:
    declared = sorted(i for i, c in adapter_map().items() if c.META.api_key_env)
    assert _adapters_needing_keys() == declared
    assert "pdf" in declared, "pdf declares ANTHROPIC_API_KEY and must be set-key-able"


def test_unknown_adapter_has_no_env_var() -> None:
    assert _integration_env("definitely-not-an-adapter") is None


@pytest.mark.parametrize("adapter_id", ADAPTER_IDS)
def test_merged_slice_exposes_the_declared_key_env(adapter_id: str) -> None:
    cls = adapter_map()[adapter_id]
    merged = integration_config({}, adapter_id)
    if cls.META.api_key_env:
        assert merged.get("api_key_env") == cls.META.api_key_env
    for key, value in cls.CONFIG_SCHEMA.items():
        assert merged[key] == value


def test_user_slice_overrides_adapter_defaults() -> None:
    cfg = {"integrations": {"brave": {"api_key_env": "CUSTOM", "default_count": 99}}}
    merged = integration_config(cfg, "brave")
    assert merged["api_key_env"] == "CUSTOM"
    assert merged["default_count"] == 99
    assert merged["default_mode"] == "llm-context"  # untouched default survives


@pytest.mark.parametrize("path", VAULT_CONFIGS, ids=lambda p: p.parent.name)
def test_shipped_configs_only_reference_real_adapters(path: Path) -> None:
    """`annas_archive` shipped in every scaffolded vault with no adapter behind it."""
    cfg = json.loads(path.read_text(encoding="utf-8"))
    declared = set(cfg.get("integrations") or {})
    ghosts = sorted(declared - set(adapter_map()))
    assert not ghosts, f"{path.name} configures nonexistent adapter(s): {ghosts}"


@pytest.mark.parametrize("adapter_id", ADAPTER_IDS)
def test_setup_checks_name_the_declared_env_var(adapter_id: str) -> None:
    """A warning that names a different variable than the adapter reads is a lie."""
    cls = adapter_map()[adapter_id]
    env = cls.META.api_key_env
    if not env:
        return
    warnings = cls.setup_checks(integration_config({}, adapter_id))
    if warnings and any("set " in w.lower() for w in warnings):
        assert any(env in w for w in warnings), f"{adapter_id}: {warnings} never names {env}"

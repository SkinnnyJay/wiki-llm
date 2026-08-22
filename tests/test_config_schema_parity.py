"""`DEFAULTS` is the schema; shipped vault configs are deltas against it.

`templates/llm-wiki/config.json` was a second, hand-maintained 254-line copy of
`DEFAULTS` with six value divergences and one live key (`allow_arbitrary_command`)
that `DEFAULTS` lacked entirely — so `merge_missing_defaults` / `doctor --fix`
could never repair it, and two of the divergences flipped a *security posture*
based on how the vault happened to be created.

Anything a shipped config restates must either match `DEFAULTS` or be listed here
as a deliberate starter override, with a reason.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from lib.config_loader import DEFAULTS  # noqa: E402

TEMPLATE = REPO / "templates" / "llm-wiki" / "config.json"
EXAMPLE = REPO / "examples" / "minimal-vault" / "config.json"

# Deliberate divergences: dotted key -> (config path stem, reason)
INTENTIONAL_OVERRIDES: dict[tuple[str, str], str] = {
    ("llm-wiki", "git.enabled"): "interactive `setup` opts the user into git; an embedded consumer resolving DEFAULTS should not get git side effects",
    ("llm-wiki", "git.init_on_setup"): "same rationale as git.enabled",
    ("minimal-vault", "benchmark.enabled"): "the worked example is a demo; benchmarks are opt-in",
}


def _leaves(d: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        if k.startswith("_"):  # _comment / _meta annotations
            continue
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            out.update(_leaves(v, key))
        else:
            out[key] = v
    return out


def _config_leaves(path: Path) -> dict[str, Any]:
    leaves = _leaves(json.loads(path.read_text(encoding="utf-8")))
    # `integrations.*` is owned by the adapter classes, not DEFAULTS.
    return {k: v for k, v in leaves.items() if not k.startswith("integrations.")}


@pytest.mark.parametrize("path", [TEMPLATE, EXAMPLE], ids=lambda p: p.parent.name)
def test_shipped_config_declares_no_key_absent_from_defaults(path: Path) -> None:
    """A key only the template knows about can never be repaired by doctor --fix."""
    unknown = sorted(set(_config_leaves(path)) - set(_leaves(DEFAULTS)))
    assert not unknown, f"{path.parent.name} declares keys DEFAULTS does not: {unknown}"


@pytest.mark.parametrize("path", [TEMPLATE, EXAMPLE], ids=lambda p: p.parent.name)
def test_value_divergences_are_declared_intentional(path: Path) -> None:
    stem = path.parent.name
    defaults = _leaves(DEFAULTS)
    undeclared = {
        key: (defaults[key], value)
        for key, value in _config_leaves(path).items()
        if key in defaults
        and value != defaults[key]
        and (stem, key) not in INTENTIONAL_OVERRIDES
    }
    assert not undeclared, (
        f"{stem} diverges from DEFAULTS without a declared reason: {undeclared}\n"
        "Either align the value or add it to INTENTIONAL_OVERRIDES with a rationale."
    )


def test_override_allowlist_does_not_outlive_its_entries() -> None:
    defaults = _leaves(DEFAULTS)
    stale = []
    for (stem, key), _reason in INTENTIONAL_OVERRIDES.items():
        path = TEMPLATE if stem == "llm-wiki" else EXAMPLE
        leaves = _config_leaves(path)
        if key not in leaves or key not in defaults or leaves[key] == defaults[key]:
            stale.append(f"{stem}:{key}")
    assert not stale, f"allowlist entries no longer diverge: {stale}"


def test_security_posture_does_not_depend_on_vault_provenance() -> None:
    """The one class of divergence that must never be allowlisted."""
    defaults = _leaves(DEFAULTS)
    assert defaults["ingestion_security.block_on_suspected"] is True
    assert defaults["ingestion_security.enabled"] is True
    assert defaults["hooks.sound.allow_arbitrary_command"] is False
    for path in (TEMPLATE, EXAMPLE):
        leaves = _config_leaves(path)
        for key in (
            "ingestion_security.block_on_suspected",
            "ingestion_security.enabled",
            "hooks.sound.allow_arbitrary_command",
        ):
            if key in leaves:
                assert leaves[key] == defaults[key], f"{path.parent.name} weakens {key}"


def test_paid_api_has_a_cost_cap_by_default() -> None:
    assert _leaves(DEFAULTS)["pdf.max_cost_usd"] is not None

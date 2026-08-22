"""wiki_configure's key policy is a fail-closed security boundary.

The deny list used to be a prefix tuple *plus* a hand-written set repeating the
same five namespaces without their trailing dot, so adding a namespace to one and
not the other silently opened a hole. The error message restated the list in prose
and had already dropped `ingestion_security.`. And the exported
`CONFIGURE_RESTART_KEYS` was wrong for three keys, including
`mcp.sse_allow_empty_token` — a real restart-affecting knob read by mcp_sse.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from mcp.ctx import (  # noqa: E402
    configure_deny_description,
    configure_key_allowed,
    configure_restart_required,
)

DENIED_BARE = ["mcp", "security", "ingestion_security", "storage", "hooks"]
DENIED_DOTTED = [
    "mcp.port",
    "mcp.sse_token",
    "security.anything",
    "ingestion_security.enabled",
    "storage.metrics_db",
    "hooks.sound.enabled",
]
DENIED_EXACT_PATHS = ["memory.dir", "benchmark.data_cache_dir", "benchmark.results_dir"]
# Near-misses that must stay ALLOWED — an exact rule must not act as a prefix.
NEAR_MISSES = ["memory.dirty", "benchmark.data_cache_dirx", "benchmark.results_dirs", "memory.enabled"]
ALLOWED = ["viewer.theme", "persona.name", "git.enabled", "compile.schema_required"]


@pytest.mark.parametrize("key", DENIED_BARE + DENIED_DOTTED + DENIED_EXACT_PATHS)
def test_sensitive_keys_denied_with_empty_allowlist(key: str) -> None:
    assert configure_key_allowed(key, []) is False


@pytest.mark.parametrize("key", NEAR_MISSES + ALLOWED)
def test_non_sensitive_keys_allowed_with_empty_allowlist(key: str) -> None:
    assert configure_key_allowed(key, []) is True


@pytest.mark.parametrize("key", DENIED_BARE + DENIED_DOTTED)
def test_non_empty_allowlist_is_fail_closed(key: str) -> None:
    """A non-empty allowlist permits only what it names."""
    assert configure_key_allowed(key, ["viewer."]) is False


def test_namespace_rule_matches_namespace_and_bare_name() -> None:
    assert configure_key_allowed("viewer", ["viewer."]) is True
    assert configure_key_allowed("viewer.theme", ["viewer."]) is True
    assert configure_key_allowed("viewerx.theme", ["viewer."]) is False


def test_exact_rule_does_not_act_as_prefix() -> None:
    assert configure_key_allowed("persona.name", ["persona.name"]) is True
    assert configure_key_allowed("persona.names", ["persona.name"]) is False


def test_malformed_allowlist_entries_are_ignored() -> None:
    assert configure_key_allowed("viewer.theme", [None, 3, "", "   ", "viewer."]) is True  # type: ignore[list-item]


@pytest.mark.parametrize(
    "key",
    [
        "mcp.enabled",
        "mcp.transport",
        "mcp.port",
        "mcp.host",
        "mcp.sse_token",
        "mcp.sse_require_loopback",
        "mcp.sse_allow_empty_token",
    ],
)
def test_restart_required_keys(key: str) -> None:
    assert configure_restart_required(key) is True


@pytest.mark.parametrize("key", ["mcp.search_backend", "viewer.theme", "git.enabled", ""])
def test_restart_not_required(key: str) -> None:
    assert configure_restart_required(key) is False


def test_deny_description_is_generated_from_the_rules() -> None:
    """The prose message had drifted; it is now derived from the data."""
    desc = configure_deny_description()
    for ns in ("mcp", "security", "ingestion_security", "storage", "hooks"):
        assert f"{ns}.*" in desc
    for exact in ("memory.dir", "benchmark.data_cache_dir", "benchmark.results_dir"):
        assert exact in desc

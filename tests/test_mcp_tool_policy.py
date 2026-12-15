"""Everything about a tool lives in its TOOLS entry.

`READ_ONLY_TOOL_NAMES` was a hand-written 26-name list over the same key space as
`TOOLS`: a new mutating tool simply absent from it was indistinguishable from one
correctly classified, and the failure mode is a write tool exposed in read_only
mode. Feature gates were name literals in registry.py, whose `ingest_enabled`
default (True) contradicted the handler's (False) -- so for a config not passed
through config_loader, `wiki_ingest` was advertised in tools/list and always
refused when called. Enum constraints were prose in the schema plus name-keyed
branches in the dispatcher plus a third check in the handler.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from lib.config_loader import DEFAULTS  # noqa: E402
from mcp.registry import build_active_tools  # noqa: E402
from mcp.tools_registry import READ_ONLY_TOOL_NAMES, TOOLS  # noqa: E402,I001

GATED = {n: s["gate"] for n, s in TOOLS.items() if s.get("gate")}


def test_every_tool_declares_whether_it_mutates() -> None:
    missing = sorted(n for n, s in TOOLS.items() if "mutates" not in s)
    assert not missing, f"tools with no `mutates` declaration: {missing}"


def test_read_only_set_is_derived_not_hand_written() -> None:
    assert READ_ONLY_TOOL_NAMES == frozenset(
        n for n, s in TOOLS.items() if not s["mutates"]
    )
    assert isinstance(READ_ONLY_TOOL_NAMES, frozenset)


def test_mutating_tools_are_absent_from_read_only_mode() -> None:
    cfg = {"mcp": {"tools_mode": "read_only", "ingest_enabled": True, "compile_enabled": True}}
    active = build_active_tools(cfg, TOOLS, READ_ONLY_TOOL_NAMES)
    leaked = sorted(n for n in active if TOOLS[n]["mutates"])
    assert not leaked, f"write tools exposed in read_only mode: {leaked}"


def test_known_write_tools_are_classified_as_mutating() -> None:
    for name in ("wiki_ingest", "wiki_configure", "wiki_kg_add", "wiki_kg_rebuild", "memory_save"):
        assert TOOLS[name]["mutates"] is True, name


def test_known_read_tools_are_not_mutating() -> None:
    for name in ("wiki_search", "wiki_status", "wiki_kg_query", "memory_recall"):
        assert TOOLS[name]["mutates"] is False, name


@pytest.mark.parametrize("name,gate", sorted(GATED.items()))
def test_gated_tool_disappears_when_its_gate_is_off(name: str, gate: str) -> None:
    active = build_active_tools({"mcp": {gate: False}}, TOOLS, READ_ONLY_TOOL_NAMES)
    assert name not in active


@pytest.mark.parametrize("name,gate", sorted(GATED.items()))
def test_gated_tool_appears_when_its_gate_is_on(name: str, gate: str) -> None:
    active = build_active_tools({"mcp": {gate: True}}, TOOLS, READ_ONLY_TOOL_NAMES)
    assert name in active


def test_gate_defaults_match_the_handlers() -> None:
    """A bare {} config must not advertise a tool whose handler will refuse it."""
    active = build_active_tools({"mcp": {}}, TOOLS, READ_ONLY_TOOL_NAMES)
    mcp_defaults = DEFAULTS["mcp"]
    for name, gate in GATED.items():
        expected = bool(mcp_defaults.get(gate, False))
        assert (name in active) is expected, f"{name} ({gate}) advertised={name in active}"


def test_ingest_is_not_advertised_by_default() -> None:
    """The specific advertised-but-dead case: registry said True, handler said False."""
    assert "wiki_ingest" not in build_active_tools({"mcp": {}}, TOOLS, READ_ONLY_TOOL_NAMES)


@pytest.mark.parametrize(
    "tool,prop,bad",
    [
        ("wiki_search", "scope", "nope"),
        ("wiki_benchmark_run", "suite", "nope"),
        ("wiki_benchmark_run", "backend", "nope"),
        ("wiki_benchmark_run", "compressor", "nope"),
    ],
)
def test_enum_is_enforced_from_the_schema(tool: str, prop: str, bad: str) -> None:
    from mcp_server import _prepare_tool_arguments

    schema = TOOLS[tool]["input_schema"]
    args = {"query": "x"} if tool == "wiki_search" else {}
    args[prop] = bad
    _filtered, err = _prepare_tool_arguments(tool, args, schema)
    assert err and prop in err and bad in err


@pytest.mark.parametrize(
    "tool,prop,good",
    [
        ("wiki_search", "scope", "memory"),
        ("wiki_benchmark_run", "suite", "locomo"),
        ("wiki_benchmark_run", "backend", "hybrid"),
    ],
)
def test_valid_enum_values_pass(tool: str, prop: str, good: str) -> None:
    from mcp_server import _prepare_tool_arguments

    schema = TOOLS[tool]["input_schema"]
    args = {"query": "x"} if tool == "wiki_search" else {}
    args[prop] = good
    _filtered, err = _prepare_tool_arguments(tool, args, schema)
    assert err is None, err


def test_enums_reach_mcp_clients_in_the_schema() -> None:
    """Enums are declared in the schema, not only described in prose."""
    scope = TOOLS["wiki_search"]["input_schema"]["properties"]["scope"]
    assert scope["enum"] == ["all", "wiki", "raw", "memory"]

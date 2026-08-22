"""Every MCP handler must degrade to a dict, never raise, when preconditions fail.

These pin three defects found by audit: `wiki_kg_rebuild` (the only mutating KG
tool) had neither a vault nor an enabled guard; `wiki_doctor` and
`wiki_search_index_status` raised instead of returning the `no_vault()` envelope.
"""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from mcp.tools_registry import TOOLS  # noqa: I001,E402


def _no_arg_tools() -> list[str]:
    """Handlers callable with zero arguments — enough to exercise the guard."""
    out = []
    for name, spec in TOOLS.items():
        handler = spec["handler"]
        sig = inspect.signature(handler)
        if all(p.default is not inspect.Parameter.empty for p in sig.parameters.values()):
            out.append(name)
    return sorted(out)


@pytest.fixture
def uninitialized_mcp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulate a server whose runtime was never initialized."""
    from mcp import ctx

    monkeypatch.setattr(ctx, "_vault", None)
    monkeypatch.setattr(ctx, "_cfg", {})
    monkeypatch.setattr(ctx, "_search", None)
    monkeypatch.setattr(ctx, "_kg", None)


@pytest.mark.parametrize("tool_name", _no_arg_tools())
def test_handler_returns_dict_without_vault(
    tool_name: str, uninitialized_mcp: None
) -> None:
    handler = TOOLS[tool_name]["handler"]
    result = handler()
    assert isinstance(result, dict), f"{tool_name} returned {type(result).__name__}"


def test_kg_rebuild_is_guarded_when_graph_disabled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The only mutating KG tool must refuse when knowledge_graph.enabled is false."""
    from mcp import ctx
    from mcp.tools_kg import tool_wiki_kg_rebuild

    vault = tmp_path / "llm-wiki"
    (vault / "wiki").mkdir(parents=True)
    (vault / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ctx, "_vault", vault)
    monkeypatch.setattr(ctx, "_cfg", {"knowledge_graph": {"enabled": False}})

    out = tool_wiki_kg_rebuild()
    assert out.get("disabled") is True
    assert not list(vault.glob(".kg*")), "rebuild wrote a graph while disabled"


def test_every_kg_tool_uses_the_same_disabled_envelope(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The seven copies of this gate had already drifted (hint present on one)."""
    from mcp import ctx, tools_kg

    vault = tmp_path / "llm-wiki"
    vault.mkdir(parents=True)
    (vault / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ctx, "_vault", vault)
    monkeypatch.setattr(ctx, "_cfg", {"knowledge_graph": {"enabled": False}})

    kg_handlers = [
        v
        for k, v in vars(tools_kg).items()
        if k.startswith("tool_wiki_") and callable(v)
    ]
    assert len(kg_handlers) >= 7
    for handler in kg_handlers:
        sig = inspect.signature(handler)
        kwargs = {
            n: ("x" if p.annotation is str else 1)
            for n, p in sig.parameters.items()
            if p.default is inspect.Parameter.empty
        }
        out = handler(**kwargs)
        assert out == {
            "disabled": True,
            "hint": "Knowledge graph disabled in config.json",
        }, f"{handler.__name__} returned {out}"

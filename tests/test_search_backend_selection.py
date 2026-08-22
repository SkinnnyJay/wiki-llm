"""The factory reports *why* the active backend is the one in use.

The branch that caused a fallback logged the reason and then discarded it. Two
other sites re-derived the answer from a `(configured, active)` pair and a third
probed `importlib.util.find_spec`, so a misconfigured `search_backend: "vector"`
degraded to grep while `wiki_status` reported `search_backend_fallback: false`,
and `doctor` could report "chromadb available" when the factory had already
degraded at runtime.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from lib.search import (  # noqa: E402
    FALLBACK_BACKEND,
    VALID_BACKENDS,
    BackendSelection,
    select_search_backend,
)


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    v = tmp_path / "llm-wiki"
    (v / "wiki").mkdir(parents=True)
    (v / "raw").mkdir()
    (v / "config.json").write_text("{}", encoding="utf-8")
    return v


def _cfg(name: str) -> dict:
    return {"mcp": {"search_backend": name}}


def test_fts5_is_the_default_and_reports_no_fallback(vault: Path) -> None:
    backend, sel = select_search_backend(vault, {})
    assert sel == BackendSelection("fts5", "fts5", None)
    assert sel.fell_back is False
    assert backend is not None


@pytest.mark.parametrize("name", ["fts5", "grep"])
def test_plain_backends_report_themselves(vault: Path, name: str) -> None:
    _, sel = select_search_backend(vault, _cfg(name))
    assert (sel.requested, sel.active, sel.fallback_reason) == (name, name, None)


def test_unknown_backend_is_reported_as_a_fallback(vault: Path) -> None:
    """Previously this silently became grep and claimed no fallback occurred."""
    _, sel = select_search_backend(vault, _cfg("vector"))
    assert sel.requested == "vector"
    assert sel.active == "grep"
    assert sel.fallback_reason == "unknown-backend"
    assert sel.fell_back is True


@pytest.mark.parametrize("requested", sorted(FALLBACK_BACKEND))
def test_missing_chromadb_names_the_reason(
    vault: Path, requested: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_import = __import__

    def fake_import(name, *a, **k):
        if name == "lib.search_chromadb" or name.startswith("chromadb"):
            raise ImportError("no chromadb")
        return real_import(name, *a, **k)

    monkeypatch.setattr("builtins.__import__", fake_import)
    _, sel = select_search_backend(vault, _cfg(requested))
    assert sel.active == FALLBACK_BACKEND[requested]
    assert sel.fallback_reason == "chromadb-not-installed"


@pytest.mark.parametrize("requested", sorted(FALLBACK_BACKEND))
def test_broken_chromadb_is_distinguished_from_missing(
    vault: Path, requested: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """"not installed" and "installed but broken" were indistinguishable."""
    import lib.search as search_mod

    class Boom:
        def __init__(self, *a, **k):
            raise RuntimeError("PersistentClient exploded")

    fake = type(sys)("lib.search_chromadb")
    fake.ChromaDBSearchBackend = Boom  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "lib.search_chromadb", fake)
    assert search_mod is not None

    _, sel = select_search_backend(vault, _cfg(requested))
    assert sel.active == FALLBACK_BACKEND[requested]
    assert sel.fallback_reason == "chromadb-init-failed"


def test_valid_backends_is_the_single_vocabulary() -> None:
    assert VALID_BACKENDS == {"fts5", "grep", "chromadb", "hybrid"}
    assert set(FALLBACK_BACKEND) <= VALID_BACKENDS
    assert set(FALLBACK_BACKEND.values()) <= VALID_BACKENDS


def test_hybrid_status_has_no_always_true_field(vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`chromadb_available: True` could never be False — the failure path
    returns an FTS5 backend whose status has no such key."""
    import lib.search as search_mod

    src = Path(search_mod.__file__).read_text(encoding="utf-8")
    assert "chromadb_available" not in src

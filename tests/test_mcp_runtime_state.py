"""`mcp.ctx` is the single owner of MCP runtime state.

`mcp_server` used to keep a writable *copy* of five globals with bidirectional
sync, and `_sync_aliases_to_ctx()` ran at dispatch time without holding
`state_lock()`. Under the threaded SSE server (up to 32 workers) a request thread
could write its pre-configure snapshot back over a `wiki_configure` that had
already committed to disk and returned `{"success": true}` — the in-process config
silently reverted.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import mcp_server as ms  # noqa: E402
from mcp import ctx  # noqa: E402


@pytest.fixture
def isolated_ctx(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    vault = tmp_path / "llm-wiki"
    (vault / "wiki").mkdir(parents=True)
    (vault / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ctx, "_vault", vault)
    monkeypatch.setattr(ctx, "_cfg", {"mcp": {"enabled": True}})
    monkeypatch.setattr(ctx, "_search", None)
    monkeypatch.setattr(ctx, "_kg", None)
    monkeypatch.setattr(ctx, "_metrics", None)
    return vault


def test_mcp_server_no_longer_owns_writable_state(isolated_ctx: Path) -> None:
    """The mirror and both sync helpers are gone."""
    assert not hasattr(ms, "_sync_aliases_to_ctx")
    assert not hasattr(ms, "_sync_aliases_from_ctx")
    assert "_vault" not in vars(ms), "mcp_server must not hold its own copy"


def test_mcp_server_still_proxies_reads(isolated_ctx: Path) -> None:
    assert ms._vault == isolated_ctx
    assert ms._cfg == ctx.get_cfg()


def test_proxy_reflects_later_ctx_writes(isolated_ctx: Path) -> None:
    """A copy would go stale here; a proxy cannot."""
    ctx.set_cfg({"mcp": {"enabled": True}, "marker": "new"})
    assert ms._cfg["marker"] == "new"


def test_unknown_attribute_still_raises(isolated_ctx: Path) -> None:
    with pytest.raises(AttributeError):
        _ = ms._definitely_not_a_real_attr


def test_configure_survives_concurrent_dispatch(isolated_ctx: Path) -> None:
    """The lost-update regression: a committed set_cfg must not be reverted."""
    committed = {"mcp": {"enabled": True}, "generation": "after-configure"}
    stop = threading.Event()
    errors: list[str] = []

    def reader() -> None:
        # Stands in for request threads calling get_active_tools()/handlers.
        while not stop.is_set():
            snapshot = ms._cfg
            if snapshot.get("generation") not in (None, "after-configure"):
                errors.append(f"observed stale generation: {snapshot.get('generation')}")

    threads = [threading.Thread(target=reader, daemon=True) for _ in range(8)]
    for t in threads:
        t.start()
    try:
        for _ in range(200):
            ctx.set_cfg(dict(committed))
    finally:
        stop.set()
        for t in threads:
            t.join(timeout=5)

    assert not errors, errors
    assert ctx.get_cfg()["generation"] == "after-configure"
    assert ms._cfg["generation"] == "after-configure"


def test_init_runtime_publishes_all_state_atomically(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No reader may see a refreshed cfg beside a stale search/kg backend."""
    vault = tmp_path / "llm-wiki"
    (vault / "wiki").mkdir(parents=True)
    (vault / "raw").mkdir()
    (vault / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ctx, "_vault", None)
    monkeypatch.setattr(ctx, "_cfg", {})
    monkeypatch.setattr(ctx, "_search", None)
    monkeypatch.setattr(ctx, "_kg", None)

    ctx.init_runtime(vault=vault)
    assert ctx.vault_ok()
    assert ctx.get_search() is not None
    assert ctx.get_kg() is not None
    assert ctx.get_metrics() is not None

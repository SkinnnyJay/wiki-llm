"""Shared MCP runtime state and vault helpers.

This module is the single owner of MCP runtime state. ``mcp_server`` proxies reads
of ``_vault``/``_cfg``/``_metrics``/``_search``/``_kg`` for backward compatibility
but can no longer write them: it used to keep a writable copy synced in both
directions, and the dispatch-time sync could revert a committed ``wiki_configure``.
Patch attributes on *this* module.
"""
from __future__ import annotations

import copy
import os
import threading
import time
from pathlib import Path
from typing import Any

from lib.config_loader import load_config
from lib.config_types import McpConfig, mcp_config
from lib.knowledge_graph import get_kg_backend
from lib.metrics import MetricsRecorder
from lib.metrics import get_metrics as factory_metrics
from lib.paths import resolve_vault
from lib.search import BackendSelection, select_search_backend

_vault: Path | None = None
_cfg: dict[str, Any] = {}
_metrics: Any = None
_search: Any = None
_kg: Any = None
_search_selection: BackendSelection | None = None
_state_lock = threading.RLock()

def _key_matches(rule: str, key: str) -> bool:
    """A rule ending in '.' matches the namespace and its bare name; else exact.

    The deny list used to be a prefix tuple *plus* a hand-written set repeating the
    same five namespaces without their trailing dot. Editing one and not the other
    silently opened a hole in a fail-closed allowlist.
    """
    if rule.endswith("."):
        return key.startswith(rule) or key == rule[:-1]
    return key == rule


#: Namespaces and exact keys wiki_configure may never write. A trailing '.' means
#: "this namespace and its bare name"; no trailing '.' means exact match only.
_CONFIGURE_DENY_RULES: tuple[str, ...] = (
    "mcp.",
    "security.",
    "ingestion_security.",
    "storage.",
    "hooks.",
    "memory.dir",
    "benchmark.data_cache_dir",
    "benchmark.results_dir",
)

#: Keys whose new value only takes effect after the server restarts.
_CONFIGURE_RESTART_RULES: tuple[str, ...] = (
    "mcp.enabled",
    "mcp.transport",
    "mcp.port",
    "mcp.host",
    "mcp.sse_",  # sse_token, sse_require_loopback, sse_allow_empty_token
)


def configure_deny_description() -> str:
    """Human-readable deny list, generated so the message cannot drift from the data."""
    namespaces = [r[:-1] + ".*" for r in _CONFIGURE_DENY_RULES if r.endswith(".")]
    exact = [r for r in _CONFIGURE_DENY_RULES if not r.endswith(".")]
    return "/".join(namespaces) + ", " + ", ".join(exact)


def configure_restart_required(key: str) -> bool:
    """True when changing ``key`` needs a server restart to take effect."""
    key = (key or "").strip()
    return any(_key_matches(r, key) or key.startswith(r) for r in _CONFIGURE_RESTART_RULES)


#: Backwards-compatible view; prefer configure_restart_required().
CONFIGURE_RESTART_KEYS = frozenset(
    {
        "mcp.enabled",
        "mcp.transport",
        "mcp.port",
        "mcp.host",
        "mcp.sse_token",
        "mcp.sse_require_loopback",
        "mcp.sse_allow_empty_token",
    }
)

_vault_md_count_cache: dict[str, Any] = {
    "t": 0.0,
    "raw_sig": None,
    "wiki_sig": None,
    "raw_n": 0,
    "wiki_n": 0,
}


def require_vault() -> Path:
    """Return the active vault path (call after ``vault_ok()`` or initialize)."""
    if _vault is None:
        raise RuntimeError("MCP vault not initialized")
    return _vault


def vault_ok() -> bool:
    return _vault is not None and (_vault / "config.json").is_file()


def no_vault() -> dict[str, Any]:
    return {"error": "No vault found", "hint": "Run: llm-wiki setup"}


def get_cfg() -> dict[str, Any]:
    return _cfg


def set_cfg(cfg: dict[str, Any]) -> None:
    global _cfg
    with _state_lock:
        _cfg = cfg


def get_search() -> Any:
    return _search


def set_search(search: Any, selection: BackendSelection | None = None) -> None:
    global _search, _search_selection
    with _state_lock:
        _search = search
        _search_selection = selection


def get_search_selection() -> BackendSelection | None:
    """Why the active backend is the one in use (None before initialize)."""
    return _search_selection


def get_kg() -> Any:
    return _kg


def set_kg(kg: Any) -> None:
    global _kg
    with _state_lock:
        _kg = kg


def get_metrics() -> Any:
    return _metrics


def set_metrics(metrics: Any) -> None:
    global _metrics
    with _state_lock:
        _metrics = metrics
        if _search is not None:
            _search._metrics = metrics  # type: ignore[attr-defined]
        if _kg is not None:
            _kg._metrics = metrics  # type: ignore[attr-defined]


def state_lock() -> threading.RLock:
    return _state_lock


def mcp_cfg() -> McpConfig:
    return mcp_config(_cfg)


def configure_key_allowed(key: str, rules: list[Any]) -> bool:
    """Allowlist for wiki_configure (fail closed for trust/path knobs)."""
    key = (key or "").strip()
    is_sensitive = any(_key_matches(r, key) for r in _CONFIGURE_DENY_RULES)
    if not rules:
        return not is_sensitive
    for r in rules:
        if not isinstance(r, str):
            continue
        r = r.strip()
        if r and _key_matches(r, key):
            return True
    return False


def _dir_sig(d: Path) -> tuple[int, int]:
    if not d.is_dir():
        return (0, 0)
    st = d.stat()
    return (int(st.st_mtime_ns), int(st.st_size))


def cached_md_counts() -> tuple[int, int]:
    """Return (raw_md_count, wiki_md_count) using mtime+TTL cache."""
    vault = require_vault()
    ttl = float(mcp_cfg().get("status_file_count_ttl_seconds") or 45)
    raw_dir = vault / "raw"
    wiki_dir = vault / "wiki"
    rs, ws = _dir_sig(raw_dir), _dir_sig(wiki_dir)
    now = time.monotonic()
    c = _vault_md_count_cache
    if (
        c.get("raw_sig") == rs
        and c.get("wiki_sig") == ws
        and now - float(c.get("t", 0)) < ttl
    ):
        return (int(c["raw_n"]), int(c["wiki_n"]))
    raw_n = len(list(raw_dir.rglob("*.md"))) if raw_dir.exists() else 0
    wiki_n = len(list(wiki_dir.rglob("*.md"))) if wiki_dir.exists() else 0
    c.update(
        {
            "t": now,
            "raw_sig": rs,
            "wiki_sig": ws,
            "raw_n": raw_n,
            "wiki_n": wiki_n,
        }
    )
    return raw_n, wiki_n


def metrics_recorder_for_read() -> Any:
    cfg = copy.deepcopy(_cfg)
    cfg.setdefault("metrics", {})["enabled"] = True
    return MetricsRecorder(require_vault(), cfg)


def safe_benchmark_data_path(data_arg: str | None) -> Path | None:
    """Resolve optional dataset path; must stay under vault or benchmark cache dir."""
    if not (data_arg or "").strip():
        return None
    p = Path(os.path.expanduser(str(data_arg).strip())).resolve()
    bcfg = _cfg.get("benchmark") or {}
    vault_r = require_vault().resolve()
    cache = Path(
        os.path.expanduser(bcfg.get("data_cache_dir", "~/.cache/llm-wiki-benchmarks"))
    ).resolve()
    for root in (vault_r, cache):
        try:
            p.relative_to(root)
            return p
        except ValueError:
            continue
    raise ValueError(
        f"data_path must be under vault ({vault_r}) or benchmark cache ({cache}); got {p}"
    )


def init_runtime(
    vault: Path | None = None,
    *,
    vault_override: str | Path | None = None,
) -> Path:
    """Load vault config and backends into module state. Returns vault path."""
    global _vault, _cfg, _metrics, _search, _kg, _search_selection
    override: str | None
    if vault is not None:
        override = str(vault)
    elif vault_override is not None:
        override = str(vault_override)
    else:
        override = None
    vault_path = resolve_vault(override=override)
    os.environ["LLM_WIKI_VAULT"] = str(vault_path.resolve())
    cfg = load_config(vault_path)
    metrics = factory_metrics(vault_path, cfg)
    search, selection = select_search_backend(vault_path, cfg)
    search._metrics = metrics  # type: ignore[attr-defined]
    kg = get_kg_backend(vault_path, cfg)
    kg._metrics = metrics  # type: ignore[attr-defined]
    # Build everything first, then publish under the lock, so no reader can observe
    # a refreshed _cfg next to a stale _search/_kg.
    with _state_lock:
        _vault, _cfg, _metrics, _search, _kg = vault_path, cfg, metrics, search, kg
        _search_selection = selection
    return vault_path

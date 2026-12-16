"""MCP write / mutate tool handlers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from lib import choices
from lib.config_loader import load_config, save_config
from lib.knowledge_graph import get_kg_backend
from lib.metrics import get_metrics as factory_metrics
from lib.paths import plugin_root
from lib.search import select_search_backend

from mcp.constants import KG_KEY, TMP_DIR
from mcp.ctx import (
    configure_deny_description,
    configure_key_allowed,
    configure_restart_required,
    get_cfg,
    get_search,
    mcp_cfg,
    no_vault,
    require_vault,
    set_cfg,
    set_kg,
    set_metrics,
    set_search,
    state_lock,
    vault_ok,
)
from mcp.tools_benchmark import tool_wiki_benchmark_run
from mcp.tools_ingest import tool_wiki_ingest
from mcp.tools_memory import tool_memory_log, tool_memory_prune, tool_memory_save
from mcp.tools_quality import tool_wiki_compile, tool_wiki_lint

__all__ = [
    "tool_memory_log",
    "tool_memory_prune",
    "tool_memory_save",
    "tool_wiki_agent_diary_append",
    "tool_wiki_benchmark_run",
    "tool_wiki_build_site",
    "tool_wiki_compile",
    "tool_wiki_configure",
    "tool_wiki_graph_build",
    "tool_wiki_ingest",
    "tool_wiki_lint",
    "tool_wiki_reindex",
]


def tool_wiki_agent_diary_append(agent_id: str, line: str, source: str = "") -> dict[str, Any]:
    """Append one markdown bullet line to an agent diary."""
    if not vault_ok():
        return no_vault()
    vault = require_vault()
    from lib.agent_diary import append_diary

    p = append_diary(vault, agent_id, line, source=source or None)
    return {"agent_id": agent_id, "path": str(p.relative_to(vault)), "ok": True}


def tool_wiki_build_site(if_stale: bool = False) -> dict[str, Any]:
    """Rebuild the static viewer. if_stale=true skips build when site is already current."""
    if not vault_ok():
        return no_vault()
    vault = require_vault()
    from lib.sitegen import build_site, site_is_stale

    if if_stale and not site_is_stale(vault):
        return {"success": True, "skipped": True, "reason": "site up-to-date"}
    try:
        out = build_site(vault, get_cfg())
        return {"success": True, "output": str(out)}
    except Exception as e:
        return {"success": False, "error": str(e)}


_LINKS_MODE = choices.LINKS


def tool_wiki_graph_build(mode: str = _LINKS_MODE, out: str = "") -> dict[str, Any]:
    """Build D3 graph bundle (HTML/JS) — distinct from wiki_graph JSON."""
    if not vault_ok():
        return no_vault()
    vault = require_vault()
    from lib.graphgen import build_graph_bundle
    from lib.path_safety import resolve_under_any

    m = str(mode).lower().strip()
    if m not in (_LINKS_MODE, choices.KNOWLEDGE):
        return {"success": False, "error": 'mode must be "links" or "knowledge"'}
    # Allow writes only under vault/.tmp or plugin/.tmp (never arbitrary paths).
    default_out = (vault / TMP_DIR / "llm-wiki-graph").resolve()
    if (out or "").strip():
        candidate = Path(out)
        out_dir = resolve_under_any(
            (vault.resolve() / TMP_DIR, plugin_root().resolve() / TMP_DIR),
            candidate,
        )
        if out_dir is None:
            return {
                "success": False,
                "error": "out must be under vault/.tmp or plugin/.tmp",
            }
    else:
        out_dir = default_out
    try:
        path = build_graph_bundle(vault, get_cfg(), out_dir, m)
        return {
            "success": True,
            "output_dir": str(path),
            "hint": f"cd {path} && python3 -m http.server 8890",
        }
    except FileNotFoundError as e:
        return {"success": False, "error": str(e)}
    except Exception as e:
        return {"success": False, "error": str(e)}


def _rebuild_backends(vault: Path) -> None:
    """Recreate metrics, search and KG from the reloaded config."""
    metrics = factory_metrics(vault, get_cfg())
    set_metrics(metrics)
    search, selection = select_search_backend(vault, get_cfg())
    search._metrics = metrics  # type: ignore[attr-defined]
    set_search(search, selection)
    kg = get_kg_backend(vault, get_cfg())
    kg._metrics = metrics  # type: ignore[attr-defined]
    set_kg(kg)


def tool_wiki_configure(key: str, value: str) -> dict[str, Any]:
    """Update a config.json key (dot-separated path, e.g. 'mcp.search_backend')."""
    if not vault_ok():
        return no_vault()
    vault = require_vault()
    rules = mcp_cfg().get("configure_allowlist") or []
    if not isinstance(rules, list):
        rules = []
    if not configure_key_allowed(key, rules):
        return {
            "success": False,
            "error": (
                "Key not allowed by mcp.configure_allowlist "
                f"(empty allowlist denies {configure_deny_description()})"
            ),
            "key": key,
        }
    with state_lock():
        cfg = load_config(vault)
        parts = key.split(".")
        target = cfg
        for part in parts[:-1]:
            if part not in target or not isinstance(target[part], dict):
                target[part] = {}
            target = target[part]
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, ValueError):
            parsed = value
        target[parts[-1]] = parsed
        save_config(vault, cfg)
        set_cfg(load_config(vault))
        restart_required = configure_restart_required(key)
        if key.startswith("mcp.search") or key.startswith(f"{KG_KEY}.") or key == KG_KEY:
            _rebuild_backends(vault)
        return {
            "success": True,
            "key": key,
            "value": parsed,
            "restart_required": restart_required,
            "hint": (
                "Restart the MCP process for transport/port/token changes to take effect"
                if restart_required
                else None
            ),
        }


def tool_wiki_reindex() -> dict[str, Any]:
    """Rebuild the search index from vault files."""
    if not vault_ok():
        return no_vault()
    return get_search().reindex()

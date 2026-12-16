"""`llm-wiki configure`: interactive prompts that edit config.json."""

from __future__ import annotations

from typing import Any

from lib.config_loader import DEFAULTS, load_config, save_config
from lib.paths import resolve_vault

DEFAULT_PERSONA_NAME = "Gennie"
SEARCH_BACKENDS = ("fts5", "grep", "chromadb", "hybrid")
DEFAULT_SEARCH_BACKEND = "fts5"
KG_BACKENDS = ("json", "sqlite")
DEFAULT_KG_BACKEND = "json"
YES_NO = ("y", "n")
FEATURE_TOGGLES = (
    ("viewer", "Static viewer", "browse wiki in a local web page"),
    ("git", "Vault git", "track changes, undo mistakes"),
    ("research_loop", "Research loop", "batch web research from task lists"),
    ("ingestion_security", "Ingestion security", "scan ingested content for threats"),
)


def _ask_toggle(cfg: dict[str, Any], section: str, prompt: str, current: object) -> None:
    answer = input(f"{prompt} [{'y' if current else 'n'}]: ").strip().lower()
    if answer in YES_NO:
        cfg.setdefault(section, {})["enabled"] = answer == "y"


def _ask_choice(
    cfg: dict[str, Any], section: str, key: str, prompt: str, choices: tuple[str, ...]
) -> None:
    answer = input(prompt).strip().lower()
    if answer in choices:
        cfg.setdefault(section, {})[key] = answer


def _ask_identity(cfg: dict[str, Any]) -> None:
    og = input(f"viewer.og_base_url [{cfg.get('viewer', {}).get('og_base_url', '')}]: ").strip()
    if og:
        cfg.setdefault("viewer", {})["og_base_url"] = og
    cur_name = (cfg.get("persona") or {}).get("name") or DEFAULTS.get("persona", {}).get(
        "name", DEFAULT_PERSONA_NAME
    )
    pn = input(f"persona.name (wiki display name) [{cur_name}]: ").strip()
    if pn:
        cfg.setdefault("persona", {})["name"] = pn


def _ask_features(cfg: dict[str, Any]) -> None:
    print()
    print("─── Feature toggles ───")
    for key, label, reason in FEATURE_TOGGLES:
        cur = cfg.get(key, {}).get("enabled", DEFAULTS.get(key, {}).get("enabled"))
        _ask_toggle(cfg, key, f"  {label} — {reason} (y/n)", cur)


def _ask_mcp(cfg: dict[str, Any]) -> None:
    print()
    print("─── MCP server ───")
    current = (cfg.get("mcp") or {}).get("enabled", True)
    _ask_toggle(cfg, "mcp", "  MCP server — agents query the wiki via MCP tools (y/n)", current)
    backend = (cfg.get("mcp") or {}).get("search_backend", DEFAULT_SEARCH_BACKEND)
    print(
        "  Search backend: fts5 (ranked) | grep (simple) | chromadb (semantic) | hybrid "
        "(FTS+Chroma RRF)"
    )
    prompt = f"  Search backend [{backend}]: "
    _ask_choice(cfg, "mcp", "search_backend", prompt, SEARCH_BACKENDS)


def _ask_knowledge_graph(cfg: dict[str, Any]) -> None:
    print()
    print("─── Knowledge graph ───")
    current = (cfg.get("knowledge_graph") or {}).get("enabled", True)
    _ask_toggle(
        cfg, "knowledge_graph", "  Knowledge graph — entity relationships from wiki (y/n)", current
    )
    backend = (cfg.get("knowledge_graph") or {}).get("backend", DEFAULT_KG_BACKEND)
    print("  KG backend: json (simple file) | sqlite (temporal queries)")
    _ask_choice(cfg, "knowledge_graph", "backend", f"  KG backend [{backend}]: ", KG_BACKENDS)


def cmd_interactive_configure() -> int:
    vault = resolve_vault()
    cfg = load_config(vault)
    print("llm-wiki configure (interactive) — enter empty to keep current")
    print("Vault:", vault)
    print()
    _ask_identity(cfg)
    _ask_features(cfg)
    _ask_mcp(cfg)
    _ask_knowledge_graph(cfg)
    save_config(vault, cfg)
    print("\nSaved.")
    return 0

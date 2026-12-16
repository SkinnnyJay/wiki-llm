"""`llm-wiki configure`: interactive prompts that edit config.json."""

from __future__ import annotations

from typing import Any

from lib.config_loader import DEFAULTS, load_config, save_config
from lib.paths import resolve_vault

from cli import defaults, keys
from cli.config_edits import set_enabled

YES_NO = ("y", "n")
FEATURE_TOGGLES = (
    (keys.VIEWER, "Static viewer", "browse wiki in a local web page"),
    ("git", "Vault git", "track changes, undo mistakes"),
    (keys.RESEARCH_LOOP, "Research loop", "batch web research from task lists"),
    (keys.INGESTION_SECURITY, "Ingestion security", "scan ingested content for threats"),
)


def _ask_toggle(cfg: dict[str, Any], section: str, prompt: str, current: object) -> None:
    answer = input(f"{prompt} [{'y' if current else 'n'}]: ").strip().lower()
    if answer in YES_NO:
        set_enabled(cfg, section, answer == "y")


def _ask_choice(
    cfg: dict[str, Any], section: str, key: str, prompt: str, choices: tuple[str, ...]
) -> None:
    answer = input(prompt).strip().lower()
    if answer in choices:
        cfg.setdefault(section, {})[key] = answer


def _ask_identity(cfg: dict[str, Any]) -> None:
    og = input(
        f"viewer.og_base_url [{cfg.get(keys.VIEWER, {}).get(keys.OG_BASE_URL, '')}]: "
    ).strip()
    if og:
        cfg.setdefault(keys.VIEWER, {})[keys.OG_BASE_URL] = og
    cur_name = (cfg.get(keys.PERSONA) or {}).get(keys.NAME) or DEFAULTS.get(keys.PERSONA, {}).get(
        keys.NAME, defaults.DEFAULT_PERSONA_NAME
    )
    pn = input(f"persona.name (wiki display name) [{cur_name}]: ").strip()
    if pn:
        cfg.setdefault(keys.PERSONA, {})[keys.NAME] = pn


def _ask_features(cfg: dict[str, Any]) -> None:
    print()
    print("─── Feature toggles ───")
    for key, label, reason in FEATURE_TOGGLES:
        cur = cfg.get(key, {}).get(keys.ENABLED, DEFAULTS.get(key, {}).get(keys.ENABLED))
        _ask_toggle(cfg, key, f"  {label} — {reason} (y/n)", cur)


def _ask_mcp(cfg: dict[str, Any]) -> None:
    print()
    print("─── MCP server ───")
    current = (cfg.get("mcp") or {}).get(keys.ENABLED, True)
    _ask_toggle(cfg, "mcp", "  MCP server — agents query the wiki via MCP tools (y/n)", current)
    backend = (cfg.get("mcp") or {}).get(keys.SEARCH_BACKEND, defaults.DEFAULT_SEARCH_BACKEND)
    print(
        "  Search backend: fts5 (ranked) | grep (simple) | chromadb (semantic) | hybrid "
        "(FTS+Chroma RRF)"
    )
    prompt = f"  Search backend [{backend}]: "
    _ask_choice(cfg, "mcp", keys.SEARCH_BACKEND, prompt, defaults.SEARCH_BACKENDS)


def _ask_knowledge_graph(cfg: dict[str, Any]) -> None:
    print()
    print("─── Knowledge graph ───")
    current = (cfg.get(keys.KNOWLEDGE_GRAPH) or {}).get(keys.ENABLED, True)
    _ask_toggle(
        cfg,
        keys.KNOWLEDGE_GRAPH,
        "  Knowledge graph — entity relationships from wiki (y/n)",
        current,
    )
    backend = (cfg.get(keys.KNOWLEDGE_GRAPH) or {}).get(keys.BACKEND, defaults.DEFAULT_KG_BACKEND)
    print("  KG backend: json (simple file) | sqlite (temporal queries)")
    prompt = f"  KG backend [{backend}]: "
    _ask_choice(cfg, keys.KNOWLEDGE_GRAPH, keys.BACKEND, prompt, defaults.KG_BACKENDS)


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

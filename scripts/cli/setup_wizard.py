"""The step-by-step feature questions `llm-wiki setup` asks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lib.config_loader import save_config

from cli import defaults, keys
from cli.config_edits import set_enabled

STEP_ANSWERS = ("s", "step", "step-by-step")


def _yn(prompt: str, default: bool) -> bool:
    hint = "Y/n" if default else "y/N"
    raw = input(f"{prompt} [{hint}]: ").strip().lower()
    if raw in ("y", "yes"):
        return True
    if raw in ("n", "no"):
        return False
    return default


def _wants_steps() -> bool:
    print()
    print("╭─────────────────────────────────────╮")
    print("│  llm-wiki setup wizard              │")
    print("╰─────────────────────────────────────╯")
    print()
    print("  Use defaults for a quick start, or step through")
    print("  each feature to customize your vault.")
    print()

    mode = input("  (d) Defaults — fast, change later  /  (s) Step-by-step: ").strip().lower()
    return mode in STEP_ANSWERS


def _ask_persona(cfg: dict[str, Any]) -> None:
    print()
    cur_name = (cfg.get(keys.PERSONA) or {}).get(keys.NAME) or defaults.DEFAULT_PERSONA_NAME
    pn = input(f"  Wiki persona name [{cur_name}]: ").strip()
    if pn:
        cfg.setdefault(keys.PERSONA, {})[keys.NAME] = pn


def _ask_core_features(cfg: dict[str, Any]) -> None:
    print()
    print("─── Core features ───")
    print()

    if _yn(
        "  Enable vault git? (track changes to wiki/, raw/, config)\n"
        "  Good for: undo mistakes, see what changed between sessions.\n"
        "  Enable",
        default=True,
    ):
        set_enabled(cfg, "git", True)
        cfg["git"]["init_on_setup"] = True
    else:
        set_enabled(cfg, "git", False)

    print()
    wants_viewer = _yn(
        "  Enable static viewer? (browse your wiki in a local web page)\n"
        "  Good for: visual overview, sharing with teammates.\n"
        "  Enable",
        default=True,
    )
    set_enabled(cfg, keys.VIEWER, wants_viewer)

    print()
    wants_security = _yn(
        "  Enable ingestion security? (scans URLs + content for threats)\n"
        "  Good for: catching malicious prompt injections in ingested content.\n"
        "  Enable",
        default=True,
    )
    set_enabled(cfg, keys.INGESTION_SECURITY, wants_security)


def _ask_mcp_server(cfg: dict[str, Any]) -> None:
    print()
    print("─── MCP server (lets agents query your wiki via tools) ───")
    print()
    print("  The MCP server gives AI agents direct access to your wiki")
    print(
        "  through MCP tools: search, knowledge graph, ingest, validate, memory, "
        "metrics, benchmarks."
    )
    print("  Without it, agents must shell out to the CLI for every operation.")
    print()
    set_enabled(cfg, "mcp", _yn("  Enable MCP server", default=True))


def _ask_search_backend(cfg: dict[str, Any]) -> None:
    print()
    print("─── Search backend ───")
    print()
    print("  (fts5)  SQLite FTS5 — BM25 ranked search, phrase matching,")
    print("          boolean queries. Zero deps (Python stdlib). [recommended]")
    print("  (grep)  Ripgrep / regex — fast literal search, no ranking.")
    print("          Simplest option, no index file.")
    print("  (chromadb) Semantic embeddings — finds conceptually similar content")
    print("          even without keyword overlap. Requires: pip install chromadb")
    print("  (hybrid)   FTS5 + Chroma reciprocal-rank fusion — needs chromadb;")
    print("          falls back to fts5 if Chroma is unavailable.")
    print()
    fallback = defaults.DEFAULT_SEARCH_BACKEND
    sb = input(f"  Search backend [{fallback}]: ").strip().lower() or fallback
    if sb in defaults.SEARCH_BACKENDS:
        cfg.setdefault("mcp", {})[keys.SEARCH_BACKEND] = sb
    else:
        print(f"  Unknown backend '{sb}', using {fallback}.")
        cfg.setdefault("mcp", {})[keys.SEARCH_BACKEND] = fallback


def _ask_kg_backend(cfg: dict[str, Any]) -> None:
    print()
    print("  (json)   JSON file — zero deps, simple, readable.")
    print("           Stored in .kg.json alongside your vault files.")
    print("  (sqlite) SQLite — better for large wikis (1000+ facts),")
    print("           temporal queries (what was true on date X). Stdlib.")
    print()
    fallback = defaults.DEFAULT_KG_BACKEND
    kb = input(f"  KG backend [{fallback}]: ").strip().lower() or fallback
    if kb in defaults.KG_BACKENDS:
        cfg[keys.KNOWLEDGE_GRAPH][keys.BACKEND] = kb
    else:
        print(f"  Unknown backend '{kb}', using {fallback}.")
        cfg[keys.KNOWLEDGE_GRAPH][keys.BACKEND] = fallback


def _ask_knowledge_graph(cfg: dict[str, Any]) -> None:
    print()
    print("─── Knowledge graph ───")
    print()
    print("  Tracks entity relationships (who decided what, project dependencies,")
    print("  team assignments) extracted from your wiki and raw files.")
    print()
    if _yn("  Enable knowledge graph", default=True):
        set_enabled(cfg, keys.KNOWLEDGE_GRAPH, True)
        _ask_kg_backend(cfg)
    else:
        set_enabled(cfg, keys.KNOWLEDGE_GRAPH, False)


def _ask_research_loop(cfg: dict[str, Any]) -> None:
    print()
    wants_research = _yn(
        "  Enable research loop? (batch web research from a task list)\n"
        "  Good for: automated research across multiple topics.\n"
        "  Enable",
        default=False,
    )
    set_enabled(cfg, keys.RESEARCH_LOOP, wants_research)


def _setup_wizard(vault: Path, cfg: dict[str, Any]) -> None:
    """Interactive setup wizard — asks about features with explanations."""
    if not _wants_steps():
        print("\n  Using defaults. Run `llm-wiki configure -i` to change later.\n")
        return

    _ask_persona(cfg)
    _ask_core_features(cfg)
    _ask_mcp_server(cfg)
    _ask_search_backend(cfg)
    _ask_knowledge_graph(cfg)
    _ask_research_loop(cfg)

    save_config(vault, cfg)
    print()
    print(f"  Settings saved to {defaults.CONFIG_FILE}.")
    print("  Change anytime with: llm-wiki configure -i")
    print()

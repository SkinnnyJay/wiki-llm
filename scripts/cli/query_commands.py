"""Read-side commands: search, wake-up, list-topics and the research loop."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from lib import text_formats
from lib.config_loader import load_config
from lib.paths import resolve_vault
from lib.research_loop import run_research_loop
from lib.search import get_search_backend

from cli import defaults, keys
from cli.arguments import ResearchLoopArgs, SearchArgs, VaultArgs, WakeupArgs


def cmd_search(args: argparse.Namespace) -> int:
    """Search vault content through the configured search backend."""
    options = SearchArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    backend = get_search_backend(vault, load_config(vault))
    results = backend.search(
        options.query,
        limit=options.limit,
        tag=options.tag,
        scope=options.scope,
    )
    print(
        json.dumps(
            {
                "results": [result.to_dict() for result in results],
                "count": len(results),
                "backend": backend.index_status().get(keys.BACKEND, text_formats.UNKNOWN),
            },
            indent=2,
        )
    )
    return 0


def cmd_research_loop_cli(args: argparse.Namespace) -> int:
    options = ResearchLoopArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    return run_research_loop(
        vault,
        cfg,
        task_id=options.task,
        dry_run=options.dry_run,
        force_adapter=options.force,
    )


def cmd_wakeup(args: argparse.Namespace) -> int:
    from lib.layers import build_wake_up, update_claude_md

    options = WakeupArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    blob = build_wake_up(vault, cfg)
    print(blob)
    if options.update_claude:
        update_claude_md(vault, cfg)
        print("Updated CLAUDE.md ## Memory Stack.", file=sys.stderr)
    return 0


def cmd_list_topics(args: argparse.Namespace) -> int:
    from lib.layers import wiki_page_for_tag

    options = VaultArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    p: Path | None = None
    for candidate in (
        vault / "raw" / defaults.TAGS_INDEX_NAME,
        vault / defaults.APP_NAME / "raw" / defaults.TAGS_INDEX_NAME,
    ):
        if candidate.exists():
            p = candidate
            break
    if p is None or not p.exists():
        print("No tag index found. Run: llm-wiki ingest ... --tags <topics>")
        return 0
    index = json.loads(p.read_text(encoding=defaults.ENCODING))
    rows = sorted(index.items(), key=lambda kv: -len(kv[1]))
    for tag, files in rows:
        wp = wiki_page_for_tag(vault, tag)
        coverage = f"-> {wp} [covered]" if wp else "no wiki page"
        print(f"  {tag:<20} {len(files):>4} raw files   {coverage}")
    return 0

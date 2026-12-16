"""Layered context protocol: wake-up blob and CLAUDE.md Memory Stack update."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from lib.config_keys import PERSONA
from lib.fields import NAME, VERSION
from lib.json_index import CorruptIndexError, load_json_object
from lib.layout import CLAUDE_MD, LOG_FILE, MARKDOWN_GLOB, TAGS_INDEX_FILE, WIKI
from lib.text_formats import DEFAULT_PERSONA_NAME, UTF8

MIN_KEPT_LINES = 2


def _load_tags_index(vault: Path) -> dict[str, list[str]]:
    p = vault / "raw" / TAGS_INDEX_FILE
    try:
        data = load_json_object(p, default_if_missing={})
    except CorruptIndexError:
        raise
    if not isinstance(data, dict):
        raise CorruptIndexError(p, "tags index root must be a JSON object")
    out: dict[str, list[str]] = {}
    for k, v in data.items():
        if isinstance(k, str) and isinstance(v, list):
            out[k] = [str(x) for x in v]
    return out


def _load_recent_log(vault: Path, n: int = 3) -> list[str]:
    log = vault / WIKI / LOG_FILE
    if not log.exists():
        return []
    lines = [line.strip() for line in log.read_text(encoding=UTF8).splitlines() if line.strip()]
    entries = [line.lstrip("-* ").strip() for line in lines if line.startswith(("-", "*"))]
    return entries[-n:]


def wiki_page_for_tag(vault: Path, tag: str) -> str | None:
    """Return relative path to wiki page for tag, or None."""
    candidates = [
        vault / WIKI / f"{tag}.md",
        vault / WIKI / "topics" / f"{tag}.md",
    ]
    for c in candidates:
        if c.exists():
            return str(c.relative_to(vault))
    return None


_wiki_page_for_tag = wiki_page_for_tag


def _approx_tokens(text: str) -> int:
    """Rough token estimate (~4 chars per token) for budgeting."""
    return max(1, len(text) // 4)


def build_wake_up(vault: Path, cfg: dict[str, Any]) -> str:
    """Generate L0+L1 context blob (default target ~170–200 tokens)."""
    persona = (cfg.get(PERSONA) or {}).get(NAME) or DEFAULT_PERSONA_NAME
    version = cfg.get(VERSION) or "?"
    layers_cfg = (cfg.get("layers") or {}) if isinstance(cfg, dict) else {}
    max_tokens = int(layers_cfg.get("wake_max_tokens", 200))
    l1_bullets = int(layers_cfg.get("l1_topic_bullets", 8))

    tags_index = _load_tags_index(vault)
    recent = _load_recent_log(vault)

    raw_count = len(list((vault / "raw").rglob(MARKDOWN_GLOB))) if (vault / "raw").exists() else 0
    wiki_count = len(list((vault / WIKI).rglob(MARKDOWN_GLOB))) if (vault / WIKI).exists() else 0

    topics_sorted = sorted(tags_index.items(), key=lambda kv: -len(kv[1]))[: max(1, l1_bullets)]
    overflow = max(0, len(tags_index) - l1_bullets)

    topic_parts = []
    for tag, files in topics_sorted:
        wiki_page = _wiki_page_for_tag(vault, tag)
        if wiki_page:
            topic_parts.append(f"{tag} ({len(files)} raw → {wiki_page} ✓)")
        else:
            topic_parts.append(f"{tag} ({len(files)} raw ⚠ no wiki page)")

    if not topic_parts:
        topics_line = "L1 topics: (none yet — run llm-wiki ingest with --tags)"
    else:
        suffix = f" (+ {overflow} more)" if overflow else ""
        topics_line = "L1 topics: " + " · ".join(topic_parts) + suffix

    lines = [
        f"L0 identity: assistant for **{persona}** (llm-wiki v{version})",
        topics_line,
        f"Corpus: {wiki_count} wiki pages | {raw_count} raw files",
    ]
    if recent:
        lines.append("Recent log: " + " · ".join(recent))

    blob = "\n".join(lines) + "\n"
    while _approx_tokens(blob) > max_tokens and len(lines) > MIN_KEPT_LINES:
        lines.pop()
        blob = "\n".join(lines) + "\n"
    return blob


def update_claude_md(vault: Path, cfg: dict[str, Any]) -> None:
    """Refresh ## Memory Stack section in llm-wiki/CLAUDE.md."""
    claude_md = vault / CLAUDE_MD
    if not claude_md.exists():
        return

    blob = build_wake_up(vault, cfg)
    section = (
        "## Memory Stack\n\n"
        "<!-- Auto-updated by: llm-wiki wake-up --update-claude -->\n"
        f"{blob}\n"
        "**L2 (on-demand)** Open wiki/ pages for the active tag/topic; use `wing`/`room` in \
frontmatter to narrow scope.\n"
        "**L3 (on-demand)** Full vault search (`llm-wiki` search / MCP `wiki_search`) when L2 \
is insufficient.\n"
    )

    text = claude_md.read_text(encoding=UTF8)
    pattern = re.compile(r"## Memory Stack\n.*?(?=\n## |\Z)", re.DOTALL)
    if pattern.search(text):
        new_text = pattern.sub(section.rstrip("\n"), text)
    else:
        new_text = text.rstrip("\n") + "\n\n" + section
    claude_md.write_text(new_text, encoding=UTF8)

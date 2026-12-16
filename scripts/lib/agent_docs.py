#!/usr/bin/env python3
"""Regenerate agent-facing docs from docs/AGENTS.shared.md.

From repo root, run:

  bin/llm-wiki sync-agent-docs

or:

  python3 scripts/llm_wiki.py sync-agent-docs

Updates:
  - rules/llm-wiki.mdc (Cursor rule body after YAML frontmatter)
  - AGENTS.md and CLAUDE.md (between <!-- BEGIN AGENTS_SHARED --> / <!-- END AGENTS_SHARED -->)

Every generated target is declared once in ``GENERATED_TARGETS``; ``sync`` renders them all and
then writes them all, and ``--check`` compares the same renders against what is on disk. That
makes ``--check`` mean exactly "``sync`` would be a no-op".

  We do **not** write under ``plugin-root/.claude/`` — a ``.claude/`` directory in a Claude Code
  plugin breaks discovery of ``skills/`` at the plugin root (see anthropics/claude-code#44120).
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib import text_formats
from lib.layout import CLAUDE_MD, DOCS_DIR, SHARED_AGENTS_DOC
from lib.text_formats import MISSING_FILE_ERROR_PREFIX, UTF8

MARKER_START = "<!-- BEGIN AGENTS_SHARED -->"
MARKER_END = "<!-- END AGENTS_SHARED -->"

MARKER_RE = re.compile(
    re.escape(MARKER_START) + r"(.*?)" + re.escape(MARKER_END),
    re.DOTALL,
)

FRONTMATTER_YAML = """---
description: wiki-llm plugin — CLI, commands/, skills, and vault workflows for Cursor
alwaysApply: true
---

"""

RULE_INTRO = "# wiki-llm (this repo)\n\n"


class RenderError(Exception):
    """A target cannot be rendered (missing file, missing markers)."""


class Target(NamedTuple):
    """One generated file: its path relative to the repo root and how to render it."""

    relpath: str
    render: Callable[[Path, str], str]


def expected_rule_mdc(body: str) -> str:
    return FRONTMATTER_YAML + RULE_INTRO + body


def _render_rule_mdc(path: Path, body: str) -> str:
    return expected_rule_mdc(body)


def _render_marked_block(path: Path, body: str) -> str:
    """Return ``path``'s text with the AGENTS_SHARED block replaced by ``body``."""
    if not path.is_file():
        raise RenderError(f"{MISSING_FILE_ERROR_PREFIX}{path}")
    text = path.read_text(encoding=UTF8)
    if not MARKER_RE.search(text):
        raise RenderError(f"error: {MARKER_START} … {MARKER_END} not found in {path}")
    block = MARKER_START + "\n" + body.rstrip() + "\n" + MARKER_END
    return MARKER_RE.sub(lambda _m: block, text, count=1)


GENERATED_TARGETS: tuple[Target, ...] = (
    Target("rules/llm-wiki.mdc", _render_rule_mdc),
    Target("AGENTS.md", _render_marked_block),
    Target(CLAUDE_MD, _render_marked_block),
)


def _shared_body(repo: Path) -> tuple[Path, str] | None:
    """Return (path to shared file, normalized body) or None if missing."""
    shared = repo / DOCS_DIR / SHARED_AGENTS_DOC
    if not shared.is_file():
        return None
    body = shared.read_text(encoding=UTF8).strip() + "\n"
    return shared, body


def _render_all(repo: Path, body: str) -> tuple[list[tuple[Path, str]], list[str]]:
    """Render every generated target. Returns ((path, text) pairs, error messages)."""
    rendered: list[tuple[Path, str]] = []
    errors: list[str] = []
    for target in GENERATED_TARGETS:
        path = repo / target.relpath
        try:
            rendered.append((path, target.render(path, body)))
        except RenderError as exc:
            errors.append(str(exc))
    return rendered, errors


def verify_agent_docs(repo: Path, *, quiet: bool = False) -> int:
    """
    Return 0 if ``rules/llm-wiki.mdc`` and marked sections in ``AGENTS.md`` / ``CLAUDE.md``
    match ``docs/AGENTS.shared.md`` — i.e. if ``sync_agent_docs`` would be a no-op.
    On success, prints a one-line OK unless ``quiet`` is True.
    """
    got = _shared_body(repo)
    if got is None:
        shared = repo / DOCS_DIR / SHARED_AGENTS_DOC
        print(
            f"{MISSING_FILE_ERROR_PREFIX}{shared} (not the llm-wiki plugin repo?)", file=sys.stderr
        )
        return 1
    shared_path, body = got
    rendered, errors = _render_all(repo, body)
    for path, want in rendered:
        if not path.is_file():
            errors.append(f"{MISSING_FILE_ERROR_PREFIX}{path}")
        elif path.read_text(encoding=UTF8) != want:
            errors.append(f"error: {path} out of sync with {shared_path}")
    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        print("hint: run: bin/llm-wiki sync-agent-docs", file=sys.stderr)
        return 1
    if not quiet:
        print(f"agent docs: OK (match {shared_path})")
    return 0


def sync_agent_docs(repo: Path) -> int:
    """Sync generated agent docs under ``repo`` (plugin root). Returns exit status.

    Renders every target before writing any, so a failure leaves the tree untouched.
    """
    got = _shared_body(repo)
    if got is None:
        shared = repo / DOCS_DIR / SHARED_AGENTS_DOC
        print(
            f"{MISSING_FILE_ERROR_PREFIX}{shared} (not the llm-wiki plugin repo?)", file=sys.stderr
        )
        return 1
    shared_path, body = got
    rendered, errors = _render_all(repo, body)
    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        return 1
    for path, text in rendered:
        path.write_text(text, encoding=UTF8)
    names = ", ".join(t.relpath for t in GENERATED_TARGETS)
    print(f"Synced from {shared_path} -> {names}")
    return 0


def main() -> None:
    repo = Path(__file__).resolve().parents[2]
    raise SystemExit(sync_agent_docs(repo))


if __name__ == text_formats.MAIN_MODULE:
    main()

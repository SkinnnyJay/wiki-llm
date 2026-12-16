"""Flags the CLI advertises must actually be read by something.

`benchmark compare --json` is parsed and ignored on purpose for compatibility, so
it is listed explicitly.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from cli.parser import build_parser

CLI_DIR = REPO / "scripts" / "cli"
#: Modules that only declare flags or name them; a mention there is not a read.
DECLARATION_SOURCES = (
    CLI_DIR / "parser.py",
    *sorted((CLI_DIR / "parsers").glob("*.py")),
    CLI_DIR / "flags.py",
    CLI_DIR / "keys.py",
)

INTENTIONALLY_INERT = {
    "benchmark_compare_json": "documented no-op, kept for CLI compatibility",
    "deps_cmd": "argparse validates the single allowed value",
}


def _declared_dests() -> dict[str, list[str]]:
    """Walk the built parser, so flags declared through helpers are seen too."""
    dests: dict[str, list[str]] = {}
    pending = [build_parser()]
    while pending:
        for action in pending.pop()._actions:
            if isinstance(action, argparse._SubParsersAction):
                pending.extend(action.choices.values())
            elif action.dest != "help":
                dests.setdefault(action.dest, list(action.option_strings) or [action.dest])
    return dests


def _consumer_blob() -> str:
    parts = []
    for root in ("scripts", "tests"):
        for p in (REPO / root).rglob("*.py"):
            if p in DECLARATION_SOURCES or ".tmp" in p.parts or "egg-info" in str(p):
                continue
            parts.append(p.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(parts)


def test_every_declared_flag_is_read_somewhere() -> None:
    blob = _consumer_blob()
    dead = [
        f"{dest} ({', '.join(flags)})"
        for dest, flags in sorted(_declared_dests().items())
        if dest not in INTENTIONALLY_INERT
        and not re.search(rf'["\']{re.escape(dest)}["\']|\b{re.escape(dest)}\b', blob)
    ]
    assert not dead, (
        "CLI flags declared but never read — either wire them up or delete them:\n  "
        + "\n  ".join(dead)
    )


def test_inert_allowlist_entries_still_exist() -> None:
    """Stops the allowlist from outliving the flags it excuses."""
    declared = _declared_dests()
    stale = sorted(d for d in INTENTIONALLY_INERT if d not in declared)
    assert not stale, f"allowlist names flags that no longer exist: {stale}"

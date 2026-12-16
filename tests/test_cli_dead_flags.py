"""Flags the CLI advertises must actually be read by something.

`benchmark compare --json` is parsed and ignored on purpose for compatibility, so
it is listed explicitly.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

CLI_DIR = REPO / "scripts" / "cli"
PARSER_SOURCES = (CLI_DIR / "parser.py", *sorted((CLI_DIR / "parsers").glob("*.py")))

INTENTIONALLY_INERT = {
    "benchmark_compare_json": "documented no-op, kept for CLI compatibility",
    "deps_cmd": "argparse validates the single allowed value",
}


def _declared_dests() -> dict[str, list[str]]:
    trees = [ast.parse(path.read_text(encoding="utf-8")) for path in PARSER_SOURCES]
    dests: dict[str, list[str]] = {}
    for node in (node for tree in trees for node in ast.walk(tree)):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_argument"
        ):
            continue
        flags = [
            a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)
        ]
        dest = None
        for kw in node.keywords:
            if kw.arg == "dest" and isinstance(kw.value, ast.Constant):
                dest = kw.value.value
        if dest is None:
            opts = [f for f in flags if f.startswith("--")]
            dest = (
                opts[0][2:].replace("-", "_")
                if opts
                else (flags[0].replace("-", "_") if flags else None)
            )
        if dest and dest != "help":
            dests.setdefault(dest, flags or [dest])
    return dests


def _consumer_blob() -> str:
    parts = []
    for root in ("scripts", "tests"):
        for p in (REPO / root).rglob("*.py"):
            if p in PARSER_SOURCES or ".tmp" in p.parts or "egg-info" in str(p):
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

"""Knowledge diff: wiki + KG changes since a git ref or previous snapshot."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from lib.choices import DIFF
from lib.fields import COUNT, ERROR, PATH, STATUS
from lib.layout import KG_JSON_FILE, KG_SQLITE_FILE, MARKDOWN_GLOB, OUTPUTS_DIR, WIKI, WIKI_PREFIX
from lib.text_formats import PREVIOUS_COMMIT, UTF8

PATH_PAIR_PARTS = 2


def _git(vault: Path, *args: str) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(vault),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    out = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, out


def wiki_paths_changed(vault: Path, since: str = PREVIOUS_COMMIT) -> dict[str, Any]:
    """List wiki/ and .kg* paths changed since git ref (requires vault git)."""
    code, _ = _git(vault, "rev-parse", "--is-inside-work-tree")
    if code != 0:
        return {
            "ok": False,
            "error": "vault is not a git repository (enable git.init_on_setup or git init)",
            "since": since,
            "changed": [],
        }
    code, out = _git(
        vault,
        DIFF,
        "--name-status",
        since,
        "--",
        WIKI_PREFIX,
        KG_JSON_FILE,
        KG_SQLITE_FILE,
        "raw/.tags.json",
    )
    changed: list[dict[str, str]] = []
    if code == 0:
        for line in out.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t", 1)
            if len(parts) == PATH_PAIR_PARTS:
                changed.append({"status": parts[0], "path": parts[1]})
            else:
                changed.append({"status": "?", "path": line})
    else:
        wiki = vault / WIKI
        if wiki.is_dir():
            for p in wiki.rglob(MARKDOWN_GLOB):
                if ".og" in p.parts:
                    continue
                changed.append(
                    {
                        "status": "A",
                        "path": p.relative_to(vault).as_posix(),
                    }
                )
    return {
        "ok": True,
        "since": since,
        "changed": changed,
        "count": len(changed),
    }


def kg_snapshot_stats(vault: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    from lib.knowledge_graph import get_kg_backend

    kg = get_kg_backend(vault, cfg)
    return kg.stats()


def knowledge_diff(
    vault: Path,
    cfg: dict[str, Any],
    *,
    since: str = PREVIOUS_COMMIT,
) -> dict[str, Any]:
    paths = wiki_paths_changed(vault, since=since)
    stats = kg_snapshot_stats(vault, cfg)
    return {
        "ok": paths.get("ok", False),
        "since": since,
        "wiki_changed": paths.get("changed", []),
        "wiki_changed_count": paths.get(COUNT, 0),
        "kg_stats": stats,
        "error": paths.get(ERROR),
    }


def format_diff_text(report: dict[str, Any]) -> str:
    lines = [f"Knowledge diff since {report.get('since')}:"]
    if report.get(ERROR):
        lines.append(f"  note: {report[ERROR]}")
    for ch in report.get("wiki_changed") or []:
        lines.append(f"  {ch.get(STATUS, '?')}\t{ch.get(PATH)}")
    if not report.get("wiki_changed"):
        lines.append("  (no wiki/.kg path changes)")
    kg = report.get("kg_stats") or {}
    if kg:
        lines.append(
            "  kg: " + ", ".join(f"{k}={v}" for k, v in kg.items() if not str(k).startswith("_"))
        )
    return "\n".join(lines) + "\n"


def write_diff_json(vault: Path, report: dict[str, Any]) -> Path:
    out = vault / OUTPUTS_DIR
    out.mkdir(parents=True, exist_ok=True)
    path = out / "knowledge-diff.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding=UTF8)
    return path

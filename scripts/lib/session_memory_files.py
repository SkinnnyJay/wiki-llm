"""Locating, naming and parsing session memory files."""

from __future__ import annotations

import datetime
import fnmatch
import re
from pathlib import Path
from typing import Any

_ROUNDS_MARKER = "<!-- llm-wiki-memory:rounds -->"
_FM_END = re.compile(r"^---\s*$", re.MULTILINE)
_SECTION_COMPACT = "## Compact summary"
_SECTION_AGENT = "## Agent notes"


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def memory_dir(vault: Path, cfg: dict[str, Any]) -> Path:
    from lib.path_safety import resolve_under

    mem = cfg.get("memory") or {}
    rel = (mem.get("dir") or "raw/memory").strip().strip("/") or "raw/memory"
    resolved = resolve_under(vault, rel)
    if resolved is None:
        raise ValueError(
            f"memory.dir escapes vault ({rel!r}); use a path under the vault (default raw/memory)"
        )
    return resolved


def memory_enabled(cfg: dict[str, Any]) -> bool:
    return bool((cfg.get("memory") or {}).get("enabled"))


def sanitize_session_id(session_id: str) -> str:
    s = session_id.strip()
    if not s:
        return "unknown"
    out = []
    for c in s:
        if c.isalnum() or c in "._-":
            out.append(c)
        else:
            out.append("_")
    return "".join(out) or "unknown"


def resolve_current_session(vault: Path) -> str:
    p = vault / ".current-session"
    if not p.is_file():
        raise FileNotFoundError(
            "No .current-session in vault — run from Claude Code hooks or pass --session-id"
        )
    sid = p.read_text(encoding="utf-8", errors="replace").strip()
    if not sid:
        raise ValueError(".current-session is empty")
    return sid


def resolve_session_arg(
    vault: Path,
    *,
    session_id: str | None,
    current: bool,
) -> str:
    if current:
        return resolve_current_session(vault)
    if session_id:
        return session_id.strip()
    raise ValueError("Pass --session-id or --current")


def _parse_simple_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, re.DOTALL)
    if not m:
        return {}, text
    fm: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip().strip('"').strip("'")
    body = text[m.end() :]
    return fm, body


def _dump_frontmatter(fm: dict[str, str]) -> str:
    lines = ["---"]
    order = ("session_id", "created", "updated", "tags", "rounds", "meta_json")
    seen: set[str] = set()
    for k in order:
        if k in fm:
            lines.append(f"{k}: {fm[k]}")
            seen.add(k)
    for k in sorted(fm.keys()):
        if k not in seen:
            lines.append(f"{k}: {fm[k]}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def _merge_tags(existing: str, new_tags: list[str] | None) -> str:
    cur = {t.strip() for t in existing.replace(",", " ").split() if t.strip()}
    if new_tags:
        cur.update(t.strip() for t in new_tags if t.strip())
    return ", ".join(sorted(cur))


def _session_paths(mem_root: Path) -> list[Path]:
    if not mem_root.is_dir():
        return []
    return sorted(mem_root.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)


def _match_session_filter(
    stem: str,
    session_id: str | None,
) -> bool:
    if not session_id:
        return True
    parts = [p.strip() for p in session_id.split(",") if p.strip()]
    return any(fnmatch.fnmatch(stem, pat) or stem == pat for pat in parts)


def _fm_tags(fm: dict[str, str]) -> list[str]:
    raw = fm.get("tags", "") or fm.get("llm_wiki_tags", "")
    return [t.strip() for t in raw.replace(",", " ").split() if t.strip()]


def _resolve_sessions(
    vault: Path,
    cfg: dict[str, Any],
    *,
    session_id: str | None = None,
    tag: str | None = None,
) -> list[Path]:
    mem_root = memory_dir(vault, cfg)
    out: list[Path] = []
    for p in _session_paths(mem_root):
        stem = p.stem
        if not _match_session_filter(stem, session_id):
            continue
        if tag:
            text = p.read_text(encoding="utf-8", errors="replace")
            fm, _ = _parse_simple_frontmatter(text)
            tags = _fm_tags(fm)
            if tag not in tags:
                continue
        out.append(p)
    return out

"""Per-agent append-only diary under raw/agents/<id>/diary.md."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from lib import choices
from lib.text_formats import DECODE_REPLACE, UTC_SECONDS_FORMAT, UTF8


def _safe_id(agent_id: str) -> str:
    return "".join(c for c in agent_id if c.isalnum() or c in "-_")[:64] or choices.DEFAULT


def _diary_path(vault: Path, agent_id: str) -> Path:
    return vault / "raw" / "agents" / _safe_id(agent_id) / "diary.md"


def read_diary(vault: Path, agent_id: str, *, max_chars: int = 0) -> str:
    p = _diary_path(vault, agent_id)
    if not p.is_file():
        return ""
    text = p.read_text(encoding=UTF8, errors=DECODE_REPLACE)
    if max_chars and len(text) > max_chars:
        return text[:max_chars] + "\n…"
    return text


def append_diary(vault: Path, agent_id: str, line: str, *, source: str | None = None) -> Path:
    p = _diary_path(vault, agent_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime(UTC_SECONDS_FORMAT)
    prefix = f"- [{ts}]"
    if source:
        prefix += f" ({source})"
    block = f"{prefix} {line.strip()}\n"
    if p.exists():
        with p.open("a", encoding=UTF8) as handle:
            handle.write(block)
    else:
        p.write_text(
            "---\n"
            "title: Agent diary\n"
            f"llm_wiki_tags: [agent-diary, {_safe_id(agent_id)}]\n"
            "---\n\n"
            "# Diary\n\n" + block,
            encoding=UTF8,
        )
    return p

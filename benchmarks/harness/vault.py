"""Lay out a throwaway vault holding one markdown file per benchmark session."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.compressors import Compressor
from lib.config_loader import DEFAULTS, deep_merge, save_config

from benchmarks.keys import BENCHMARK, CONTENT, ENCODING, ROLE, ROLE_ASSISTANT, ROLE_USER

MAX_SESSION_FILE_STEM = 200


def _sanitize_id(sess_id: str) -> str:
    return re.sub(r"[^\w.\-]+", "_", str(sess_id))[:MAX_SESSION_FILE_STEM]


def session_markdown_body(
    session: list[dict[str, Any]],
    *,
    include_assistant: bool = True,
) -> str:
    """Format LongMemEval session turns as markdown."""
    lines: list[str] = []
    for turn in session:
        role = turn.get(ROLE, ROLE_USER)
        content = turn.get(CONTENT, "")
        if role == ROLE_ASSISTANT and not include_assistant:
            continue
        prefix = "User" if role == ROLE_USER else "Assistant"
        lines.append(f"**{prefix}:** {content}")
    return "\n\n".join(lines)


@dataclass
class _VaultSessions:
    sessions: list[list[dict[str, Any]]]
    session_ids: list[str]
    dates: list[str]
    compressor: Compressor
    subdir: str = "raw/bench"


def write_benchmark_vault(vault: Path, cfg: dict[str, Any], **options: Any) -> dict[str, str]:
    """
    Write one markdown file per session. Returns mapping path -> session_id.

    Options: ``sessions``, ``session_ids``, ``dates``, ``compressor`` (all required),
    ``subdir``.
    """
    opts = _VaultSessions(**options)
    (vault / opts.subdir).mkdir(parents=True, exist_ok=True)
    path_to_sid: dict[str, str] = {}
    for session, sid, date in zip(opts.sessions, opts.session_ids, opts.dates, strict=False):
        body = session_markdown_body(session, include_assistant=True)
        compressed = opts.compressor.compress(body, metadata={"session_id": sid, "date": date})
        safe = _sanitize_id(sid)
        rel = f"{opts.subdir}/{safe}.md"
        full = vault / rel
        fm = "\n".join(
            [
                "---",
                f'title: "Session {safe}"',
                f"session_id: {json.dumps(sid)}",
                f"bench_date: {json.dumps(date)}",
                "---",
                "",
            ]
        )
        full.write_text(fm + compressed, encoding=ENCODING)
        path_to_sid[rel.replace("\\", "/")] = sid
    return path_to_sid


def build_benchmark_config(
    base_cfg: dict[str, Any], overrides: dict[str, Any] | None = None
) -> dict[str, Any]:
    cfg = deep_merge(deep_merge(DEFAULTS, base_cfg), overrides or {})
    cfg.setdefault(
        BENCHMARK,
        deep_merge(DEFAULTS.get(BENCHMARK, {}), cfg.get(BENCHMARK) or {}),
    )
    return cfg


def ensure_vault_config(vault: Path, cfg: dict[str, Any]) -> None:
    save_config(vault, cfg)
    (vault / "wiki").mkdir(parents=True, exist_ok=True)
    (vault / "raw").mkdir(parents=True, exist_ok=True)

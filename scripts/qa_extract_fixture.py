#!/usr/bin/env python3
"""Extract a golden replay JSON fixture from a Claude stream-json recording (JSONL).

Usage:
  python3 scripts/qa_extract_fixture.py tests/fixtures/recordings/cli-smoke-*.jsonl \\
    -o tests/fixtures/golden/cli-smoke.json

Heuristic: collects Bash tool commands and simple file existence hints from tool results.
Review and edit the output before committing.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib import choices, fields, layout, text_formats
from script_common import (
    COMMAND_KEY,
    CONFIG_FILE,
    ENCODING,
    MAIN_MODULE,
    MESSAGE_KEY,
    NAME_KEY,
    PLUGIN_NAME,
    TYPE_KEY,
    report_written,
)

REPO = Path(__file__).resolve().parent.parent


def _looks_like_llm_wiki_bash(cmd: str) -> bool:
    s = cmd.strip()
    if PLUGIN_NAME in s or layout.CLI_SCRIPT in s:
        return True
    return bool(re.search(r"python3?\s+.*llm_wiki\.py", s))


def _split_llm_wiki_argv(cmd: str) -> list[str] | None:
    """If cmd is a simple `llm-wiki sub ...` or `python ... llm_wiki.py sub ...`, return argv
    after script."""
    s = cmd.strip()
    if s.startswith("cd ") and "&&" in s:
        parts = s.split("&&")
        s = parts[-1].strip()
    m = re.match(r"^(?:[^\s]+\/)?llm-wiki\s+(.+)$", s)
    if m:
        rest = m.group(1)
        return _shell_split(rest)
    m2 = re.search(r"llm_wiki\.py\s+(.+)$", s)
    if m2:
        return _shell_split(m2.group(1))
    return None


def _shell_split(line: str) -> list[str]:
    """Very small splitter for typical llm-wiki args (no nested quotes)."""
    out: list[str] = []
    cur = []
    in_q: str | None = None
    for ch in line:
        if in_q:
            if ch == in_q:
                in_q = None
            else:
                cur.append(ch)
        elif ch in "'\"":
            in_q = ch
        elif ch.isspace():
            if cur:
                out.append("".join(cur))
                cur = []
        else:
            cur.append(ch)
    if cur:
        out.append("".join(cur))
    return out


def scenario_name(path: Path) -> str:
    """Recover the scenario name from ``<name>-<timestamp>.jsonl``.

    The timestamp (``%Y%m%dT%H%M%SZ``) has no hyphens, so only the last segment is
    the timestamp; scenario names may contain hyphens.
    """
    stem = path.stem
    if not stem:
        return "golden"
    return stem.rsplit("-", 1)[0] or stem


def _bash_step(block: object) -> dict | None:
    """The replay step for an llm-wiki Bash tool call, or None for other blocks."""
    if not isinstance(block, dict) or block.get(TYPE_KEY) != "tool_use":
        return None
    inp = block.get("input") or {}
    if block.get(NAME_KEY, "") != "Bash" or not isinstance(inp, dict):
        return None
    cmd = inp.get(COMMAND_KEY) or ""
    if not _looks_like_llm_wiki_bash(cmd):
        return None
    argv = _split_llm_wiki_argv(cmd)
    target: dict = {"argv": argv} if argv else {COMMAND_KEY: cmd}
    return {**target, "expect_exit_0": True, "stdout_contains": []}


def extract_from_recording(path: Path) -> dict:
    steps: list[dict] = []

    for line in path.read_text(encoding=ENCODING, errors=text_formats.DECODE_REPLACE).splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg = obj.get(MESSAGE_KEY) or obj
        if isinstance(msg, dict):
            content = msg.get(fields.CONTENT) or msg.get("delta", {})
            if isinstance(content, list):
                for block in content:
                    step = _bash_step(block)
                    if step:
                        steps.append(step)

    deduped: list[dict] = []
    for s in steps:
        if (
            deduped
            and deduped[-1].get("argv") == s.get("argv")
            and deduped[-1].get(COMMAND_KEY) == s.get(COMMAND_KEY)
        ):
            continue
        deduped.append(s)

    return {
        "name": scenario_name(path),
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "steps": deduped
        or [{"argv": [choices.VALIDATE], "expect_exit_0": True, "stdout_contains": ["OK"]}],
        "file_checks": [
            {"path": "wiki/index.md", "exists": True},
            {"path": CONFIG_FILE, "exists": True},
        ],
        "purge_vault_after": True,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract golden JSON from stream-json recording")
    ap.add_argument("recording", type=Path, help="Path to .jsonl recording")
    ap.add_argument("-o", "--output", type=Path, help="Write golden fixture (default: stdout)")
    args = ap.parse_args()
    if not args.recording.is_file():
        print(f"Not a file: {args.recording}", file=sys.stderr)
        return 1
    data = extract_from_recording(args.recording)
    text = json.dumps(data, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding=ENCODING)
        report_written(args.output)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == MAIN_MODULE:
    sys.exit(main())

#!/usr/bin/env python3
"""Record Claude Code CLI runs as stream-json for golden fixture extraction.

Usage (from plugin repo root):
  python3 scripts/qa_record.py --scenario cli-smoke
  python3 scripts/qa_record.py --all

Requires: claude on PATH and a working Claude Code login (subscription/OAuth by default; API keys
stripped from the subprocess env unless --bare or --keep-anthropic-env). Writes to
tests/fixtures/recordings/ (gitignored).
Next: python3 scripts/qa_extract_fixture.py tests/fixtures/recordings/<file>.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from lib import choices, layout
from lib.claude_env import strip_anthropic_api_credentials
from script_common import (
    CONFIG_FILE,
    ENCODING,
    MAIN_MODULE,
    NAME_KEY,
    PLUGIN_NAME,
    STORE_TRUE,
    VAULT_ENV,
    WIKI_DIR,
    report_written,
)

RECORDINGS = REPO / "tests" / "fixtures" / "recordings"
BIN_LLM_WIKI = REPO / "bin" / PLUGIN_NAME
SMALL_BUDGET_USD = "0.50"
PYTHONPATH_ENV = "PYTHONPATH"


def recording_path(name: str, ts: str) -> Path:
    """Recording filename; scripts/qa_extract_fixture.scenario_name reverses it."""
    return RECORDINGS / f"{name}-{ts}.jsonl"


RECORD_SCENARIOS = [
    {
        "name": "setup-defaults",
        "prompt": (
            "Run the shell command to scaffold a vault with defaults only. Use:\n"
            "  cd {proj} && {llm_wiki} setup --defaults\n"
            "where {proj} is the empty project directory provided. Do not ask questions. "
            "Print the last few lines of stdout."
        ),
        "budget": "1.00",
        "timeout": 180,
        "fresh_project": True,
    },
    {
        "name": "cli-smoke",
        "prompt": (
            "Run: llm-wiki validate && llm-wiki list-topics\n"
            "from the vault root (bash). Show stdout."
        ),
        "budget": SMALL_BUDGET_USD,
        "timeout": 120,
        "fresh_project": False,
    },
    {
        "name": "query-auth",
        "prompt": (
            "Using Read/Grep only on the vault wiki/, answer in one sentence: "
            "what do we know about authentication? Cite a wiki path."
        ),
        "budget": SMALL_BUDGET_USD,
        "timeout": 120,
        "fresh_project": False,
    },
    {
        "name": "status-check",
        "prompt": "Run: llm-wiki integrations status\nReport the output briefly.",
        "budget": SMALL_BUDGET_USD,
        "timeout": 120,
        "fresh_project": False,
    },
    {
        "name": "full-pipeline",
        "prompt": ("Run: llm-wiki validate && llm-wiki build-site\nReport OK or errors."),
        "budget": "2.00",
        "timeout": 300,
        "fresh_project": False,
    },
]


def _seed_vault(parent: Path) -> Path:
    vault = parent / PLUGIN_NAME
    vault.mkdir(parents=True)
    (vault / WIKI_DIR).mkdir()
    (vault / "raw").mkdir()
    cfg = {
        "version": 1,
        "persona": {"name": "RecordBot"},
        "viewer": {"enabled": True},
        "git": {"enabled": False},
        "mcp": {"enabled": True, "search_backend": choices.FTS5},
        "knowledge_graph": {"enabled": True, "backend": choices.JSON_FORMAT},
        "memory": {"enabled": False},
        "integrations": {},
        "storage": {},
    }
    (vault / CONFIG_FILE).write_text(json.dumps(cfg, indent=2) + "\n", encoding=ENCODING)
    (vault / layout.CLAUDE_MD).write_text("# V\n", encoding=ENCODING)
    (vault / WIKI_DIR / layout.INDEX_FILE).write_text("# Index\n", encoding=ENCODING)
    (vault / WIKI_DIR / "log.md").write_text("# Log\n", encoding=ENCODING)
    (vault / WIKI_DIR / "auth.md").write_text("# Auth\nOAuth.\n", encoding=ENCODING)
    return vault


@dataclass
class _Recording:
    """One ``claude -p`` run and the flags that shape it."""

    prompt: str
    vault: Path | None
    budget: str
    timeout: int
    output_path: Path
    bare: bool
    no_max_budget: bool
    keep_anthropic_env: bool


def _claude_env(run: _Recording) -> dict[str, str]:
    env = dict(os.environ)
    p = str(SCRIPT_DIR)
    prev = env.get(PYTHONPATH_ENV, "")
    env[PYTHONPATH_ENV] = p if not prev else f"{p}{os.pathsep}{prev}"
    if run.vault is not None:
        env[VAULT_ENV] = str(run.vault)
    if not run.bare and not run.keep_anthropic_env:
        env = strip_anthropic_api_credentials(env)
    return env


def _claude_command(claude: str, run: _Recording) -> list[str]:
    cmd = [claude, "-p"]
    if run.bare:
        cmd.append("--bare")
    else:
        # Avoid merging ~/.claude/settings.json env (API key).
        ss = os.environ.get("CLAUDE_RUNNER_SETTING_SOURCES", "project").strip()
        if ss:
            cmd.extend(["--setting-sources", ss])
    cmd.extend(
        [
            "--no-session-persistence",
            "--dangerously-skip-permissions",
        ]
    )
    if not run.no_max_budget:
        cmd.extend(["--max-budget-usd", run.budget])
    cmd.extend(
        [
            "--verbose",
            "--output-format",
            "stream-json",
            "--include-hook-events",
        ]
    )
    cmd.extend(["--plugin-dir", str(REPO)])
    if run.vault is not None:
        cmd.extend(["--add-dir", str(run.vault)])
    cmd.extend(["--", run.prompt])
    return cmd


def _run_claude(run: _Recording) -> int:
    claude = shutil.which(choices.CLAUDE)
    if not claude:
        print("claude CLI not on PATH", file=sys.stderr)
        return 1
    RECORDINGS.mkdir(parents=True, exist_ok=True)
    env = _claude_env(run)
    cmd = _claude_command(claude, run)
    print("Recording to", run.output_path, file=sys.stderr)
    with open(run.output_path, "w", encoding=ENCODING) as f:
        r = subprocess.run(
            cmd,
            cwd=str(REPO),
            env=env,
            stdout=f,
            stderr=subprocess.PIPE,
            text=True,
            timeout=run.timeout,
        )
    if r.returncode != 0:
        print(r.stderr, file=sys.stderr)
        return r.returncode
    report_written(run.output_path)
    return 0


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Record Claude -p stream-json for QA fixtures")
    ap.add_argument("--scenario", metavar="NAME", help="Scenario name")
    ap.add_argument("--all", action=STORE_TRUE, help="Run every scenario")
    ap.add_argument(
        "--bare",
        action=STORE_TRUE,
        help=(
            "Pass --bare to claude (API key only; disables OAuth/keychain — not for "
            "subscription auth)"
        ),
    )
    ap.add_argument(
        "--no-max-budget",
        action=STORE_TRUE,
        help="Omit --max-budget-usd (use with Claude Code subscription; flag caps API spend)",
    )
    ap.add_argument(
        "--keep-anthropic-env",
        action=STORE_TRUE,
        help="Pass ANTHROPIC_API_KEY through (default: strip for subscription/OAuth CLI login)",
    )
    return ap


def _record_scenario(sc: dict, args: argparse.Namespace, llm: str) -> int:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = recording_path(sc[NAME_KEY], ts)
    with tempfile.TemporaryDirectory(prefix="qa-record-") as td:
        base = Path(td)
        if sc.get("fresh_project"):
            proj = base / "proj"
            proj.mkdir()
            prompt = sc["prompt"].format(proj=str(proj), llm_wiki=llm)
            vault_path: Path | None = None
        else:
            v = _seed_vault(base)
            prompt = sc["prompt"]
            vault_path = v
        return _run_claude(
            _Recording(
                prompt=prompt,
                vault=vault_path,
                budget=sc["budget"],
                timeout=int(sc["timeout"]),
                output_path=out,
                bare=args.bare,
                no_max_budget=args.no_max_budget,
                keep_anthropic_env=args.keep_anthropic_env,
            )
        )


def main() -> int:
    ap = _build_parser()
    args = ap.parse_args()
    if not args.scenario and not args.all:
        ap.print_help()
        print(
            "\nScenarios:",
            ", ".join(s[NAME_KEY] for s in RECORD_SCENARIOS),
            file=sys.stderr,
        )
        return 1

    scenarios = (
        RECORD_SCENARIOS
        if args.all
        else [s for s in RECORD_SCENARIOS if s[NAME_KEY] == args.scenario]
    )
    if not scenarios:
        print(f"Unknown scenario: {args.scenario}", file=sys.stderr)
        return 1

    llm = str(BIN_LLM_WIKI) if BIN_LLM_WIKI.is_file() else PLUGIN_NAME
    rc = 0
    for sc in scenarios:
        r = _record_scenario(sc, args, llm)
        if r != 0:
            rc = r
    return rc


if __name__ == MAIN_MODULE:
    sys.exit(main())

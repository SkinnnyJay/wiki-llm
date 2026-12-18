"""Agent doc sync verification (plugin repo)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
LLM_WIKI = REPO / "scripts" / "llm_wiki.py"
sys.path.insert(0, str(SCRIPTS))


def test_verify_agent_docs_matches_shared():
    from lib.agent_docs import verify_agent_docs

    assert verify_agent_docs(REPO, quiet=True) == 0


def test_check_plugin_repo_cli_matches_qa_gate() -> None:
    """``llm-wiki check --plugin-repo`` (agent docs + compileall)."""
    env = os.environ.copy()
    p = str(SCRIPTS)
    env["PYTHONPATH"] = p + os.pathsep + env.get("PYTHONPATH", "") if env.get("PYTHONPATH") else p
    r = subprocess.run(
        [sys.executable, str(LLM_WIKI), "check", "--plugin-repo"],
        cwd=str(REPO),
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr + r.stdout


def _seed_fake_repo(root: Path) -> None:
    """Minimal plugin-repo shape: the shared source plus every generated target."""
    from lib.agent_docs import MARKER_END, MARKER_START

    (root / "docs").mkdir(parents=True, exist_ok=True)
    (root / "rules").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "AGENTS.shared.md").write_text("## Shared\n\nbody text\n", encoding="utf-8")
    (root / "rules" / "llm-wiki.mdc").write_text("stale\n", encoding="utf-8")
    for name in ("AGENTS.md", "CLAUDE.md"):
        (root / name).write_text(
            f"# {name}\n\nintro\n\n{MARKER_START}\nstale\n{MARKER_END}\n\noutro\n",
            encoding="utf-8",
        )


def test_sync_then_verify_round_trip(tmp_path: Path) -> None:
    """``--check`` must mean exactly "sync would be a no-op"."""
    from lib.agent_docs import sync_agent_docs, verify_agent_docs

    _seed_fake_repo(tmp_path)
    assert verify_agent_docs(tmp_path, quiet=True) == 1
    assert sync_agent_docs(tmp_path) == 0
    assert verify_agent_docs(tmp_path, quiet=True) == 0
    generated = (
        tmp_path / "AGENTS.md",
        tmp_path / "CLAUDE.md",
        tmp_path / "rules/llm-wiki.mdc",
    )
    before = [p.read_bytes() for p in generated]
    assert sync_agent_docs(tmp_path) == 0
    assert [p.read_bytes() for p in generated] == before


def test_verify_catches_a_perturbed_target(tmp_path: Path) -> None:
    from lib.agent_docs import sync_agent_docs, verify_agent_docs

    _seed_fake_repo(tmp_path)
    assert sync_agent_docs(tmp_path) == 0
    target = tmp_path / "CLAUDE.md"
    target.write_text(
        target.read_text(encoding="utf-8").replace("body text", "drift"),
        encoding="utf-8",
    )
    assert verify_agent_docs(tmp_path, quiet=True) == 1


def test_verify_catches_whitespace_only_drift(tmp_path: Path) -> None:
    """Padding-only drift in the shared block must be caught."""
    from lib.agent_docs import MARKER_START, sync_agent_docs, verify_agent_docs

    _seed_fake_repo(tmp_path)
    assert sync_agent_docs(tmp_path) == 0
    target = tmp_path / "AGENTS.md"
    target.write_text(
        target.read_text(encoding="utf-8").replace(MARKER_START + "\n", MARKER_START + "\n\n"),
        encoding="utf-8",
    )
    assert verify_agent_docs(tmp_path, quiet=True) == 1


def test_sync_is_all_or_nothing_when_a_target_is_broken(tmp_path: Path) -> None:
    """A bad second target must not leave the first one already rewritten."""
    from lib.agent_docs import sync_agent_docs

    _seed_fake_repo(tmp_path)
    (tmp_path / "CLAUDE.md").write_text("# CLAUDE.md\n\nno markers here\n", encoding="utf-8")
    rule = tmp_path / "rules" / "llm-wiki.mdc"
    agents_before = (tmp_path / "AGENTS.md").read_bytes()
    rule_before = rule.read_bytes()
    assert sync_agent_docs(tmp_path) == 1
    assert rule.read_bytes() == rule_before
    assert (tmp_path / "AGENTS.md").read_bytes() == agents_before


def test_sync_reports_missing_shared_source(tmp_path: Path) -> None:
    from lib.agent_docs import sync_agent_docs, verify_agent_docs

    assert sync_agent_docs(tmp_path) == 1
    assert verify_agent_docs(tmp_path, quiet=True) == 1


def test_agent_docs_runs_by_path_without_scripts_on_the_path(tmp_path: Path) -> None:
    _seed_fake_repo(tmp_path)
    shutil.copytree(SCRIPTS / "lib", tmp_path / "scripts" / "lib")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    r = subprocess.run(
        [sys.executable, str(tmp_path / "scripts" / "lib" / "agent_docs.py")],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr + r.stdout


def test_shared_doc_links_resolve_from_every_generated_file() -> None:
    """Copied to the repo root and rules/, so links must be absolute."""
    import re

    text = (REPO / "docs" / "AGENTS.shared.md").read_text(encoding="utf-8")
    relative = [
        target
        for target in re.findall(r"\]\(([^)\s]+)\)", text)
        if not target.startswith(("http://", "https://", "#"))
    ]
    assert relative == []

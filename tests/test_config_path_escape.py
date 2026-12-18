"""Config-supplied paths must not reach outside their root."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO))

from lib.research_loop import run_research_loop
from mcp.ctx import configure_key_allowed

from benchmarks.harness.records import append_repo_benchmark_runs_jsonl


@pytest.mark.parametrize(
    "key",
    ["benchmark.repo_runs_jsonl_path", "benchmark.peers.cache_dir", "research_loop.tasks_file"],
)
def test_path_keys_are_denied_to_wiki_configure(key: str) -> None:
    assert configure_key_allowed(key, []) is False


def test_runs_jsonl_path_cannot_escape_plugin_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "plugin"
    root.mkdir()
    victim = tmp_path / "victim"
    victim.mkdir()
    monkeypatch.setattr("lib.paths.plugin_root", lambda: root)
    cfg = {
        "benchmark": {"append_repo_runs_jsonl": True, "repo_runs_jsonl_path": "../victim/target"}
    }
    out = append_repo_benchmark_runs_jsonl(cfg, summary={}, vault=tmp_path)
    assert out is None
    assert list(victim.iterdir()) == []


def test_tasks_file_cannot_escape_vault(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    (tmp_path / "outside.json").write_text('{"tasks": [{"run": true}]}')
    cfg = {"research_loop": {"enabled": True, "tasks_file": "../outside.json"}}
    assert run_research_loop(vault, cfg, dry_run=True) == 1
    assert "[dry-run]" not in capsys.readouterr().out

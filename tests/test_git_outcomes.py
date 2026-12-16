"""`git_snapshot` returns an outcome, not prose, so a failed commit cannot exit
successfully and a vault with no repository is not reported as enabled.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from lib import git as vgit  # noqa: E402

CFG = {"git": {"enabled": True}}


def _init(vault: Path) -> None:
    vault.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(vault), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(vault), "config", "user.email", "t@t.test"], check=True)
    subprocess.run(["git", "-C", str(vault), "config", "user.name", "t"], check=True)


def test_disabled_raises_its_own_error(tmp_path: Path) -> None:
    with pytest.raises(vgit.GitDisabledError):
        vgit.git_snapshot(tmp_path, {"git": {"enabled": False}}, "m")


def test_missing_repo_raises_rather_than_returning_prose(tmp_path: Path) -> None:
    with pytest.raises(vgit.GitRepoMissingError):
        vgit.git_snapshot(tmp_path, CFG, "m")


def test_has_repo_is_the_single_predicate(tmp_path: Path) -> None:
    assert vgit.has_repo(tmp_path) is False
    _init(tmp_path)
    assert vgit.has_repo(tmp_path) is True


def test_successful_commit_reports_committed(tmp_path: Path) -> None:
    _init(tmp_path)
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "a.md").write_text("# a\n", encoding="utf-8")
    snap = vgit.git_snapshot(tmp_path, CFG, "[test] add a")
    assert snap.committed is True
    assert snap.nothing_to_commit is False
    assert snap.ok is True
    assert "Committed" in snap.message


def test_nothing_to_commit_is_a_success(tmp_path: Path) -> None:
    """A snapshot hook firing twice must not be treated as a failure."""
    _init(tmp_path)
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "a.md").write_text("# a\n", encoding="utf-8")
    vgit.git_snapshot(tmp_path, CFG, "[test] first")
    snap = vgit.git_snapshot(tmp_path, CFG, "[test] second")
    assert snap.committed is False
    assert snap.nothing_to_commit is True
    assert snap.ok is True


def test_real_failure_is_not_ok(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A commit that fails for a real reason must be distinguishable."""
    _init(tmp_path)
    (tmp_path / "wiki").mkdir()
    (tmp_path / "wiki" / "a.md").write_text("# a\n", encoding="utf-8")

    real_run = vgit._run

    def fake(vault, args, check=True):
        if args and args[0] == "commit":
            return subprocess.CompletedProcess(args, 1, "", "fatal: pre-commit hook refused")
        return real_run(vault, args, check=check)

    monkeypatch.setattr(vgit, "_run", fake)
    snap = vgit.git_snapshot(tmp_path, CFG, "[test] blocked")
    assert snap.committed is False
    assert snap.nothing_to_commit is False
    assert snap.ok is False
    assert "pre-commit" in snap.message


def test_mcp_status_separates_enabled_from_initialized(tmp_path: Path, monkeypatch) -> None:
    from mcp import ctx
    from mcp.tools_read import tool_wiki_git_status

    vault = tmp_path / "llm-wiki"
    vault.mkdir()
    (vault / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ctx, "_vault", vault)
    monkeypatch.setattr(ctx, "_cfg", {"git": {"enabled": True}})

    out = tool_wiki_git_status()
    assert out["enabled"] is True
    assert out["initialized"] is False
    assert "No .git" not in str(out.get("status", ""))


def test_log_on_a_repo_without_commits_says_so(tmp_path: Path) -> None:
    _init(tmp_path)
    assert vgit.git_log(tmp_path, CFG) == "No commits yet."
    assert vgit.git_log(tmp_path, CFG, since="1 week ago", grep="x") == "No commits yet."
    assert vgit.git_log_json(tmp_path, CFG) == []
    assert vgit.git_lifecycle_audit(tmp_path, CFG) == []


def test_log_still_raises_on_a_broken_repo(tmp_path: Path) -> None:
    """Only an unborn HEAD is "no commits"; any other git failure stays loud."""
    (tmp_path / ".git").mkdir()
    with pytest.raises(subprocess.CalledProcessError):
        vgit.git_log(tmp_path, CFG)

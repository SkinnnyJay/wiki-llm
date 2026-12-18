"""Hook shell scripts: stdin JSON, env, exit 0."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
LLM_WIKI = SCRIPTS / "llm_wiki.py"


def _env_with_scripts(extra: dict[str, str]) -> dict[str, str]:
    env = dict(os.environ)
    env.update(extra)
    p = str(SCRIPTS)
    prev = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = p if not prev else f"{p}{os.pathsep}{prev}"
    return env


def _minimal_vault(tmp: Path) -> Path:
    vault = tmp / "llm-wiki"
    vault.mkdir(parents=True)
    (vault / "wiki").mkdir()
    (vault / "raw").mkdir()
    (vault / "raw" / "memory").mkdir(parents=True)
    cfg = {
        "version": 1,
        "persona": {"name": "HookTest"},
        "viewer": {"enabled": False},
        "git": {"enabled": False},
        "mcp": {"enabled": True, "search_backend": "fts5"},
        "knowledge_graph": {"enabled": True, "backend": "json"},
        "memory": {"enabled": True, "dir": "raw/memory", "max_sessions": 50},
        "integrations": {},
        "storage": {},
    }
    (vault / "config.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    (vault / "CLAUDE.md").write_text("# Rules\n", encoding="utf-8")
    (vault / "wiki" / "index.md").write_text("# Index\n", encoding="utf-8")
    (vault / "wiki" / "log.md").write_text("# Log\n", encoding="utf-8")
    return vault


@pytest.fixture
def hook_env(tmp_path: Path) -> dict[str, str]:
    if not shutil.which("jq"):
        pytest.skip("jq not on PATH (required by hooks/llm_wiki_memory.sh)")
    vault = _minimal_vault(tmp_path)
    return {
        "LLM_WIKI_VAULT": str(vault),
        "CLAUDE_PLUGIN_ROOT": str(REPO),
    }


def _run_hook(
    script: str, stdin: str | None, env: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    path = REPO / script
    assert path.is_file(), path
    return subprocess.run(
        ["bash", str(path)],
        input=stdin or "",
        text=True,
        cwd=str(REPO),
        env=_env_with_scripts(env),
        capture_output=True,
    )


def test_hook_memory_stop_writes_current_session(hook_env: dict[str, str]) -> None:
    vault = Path(hook_env["LLM_WIKI_VAULT"])
    payload = {
        "session_id": "test-abc-hook",
        "hook_event_name": "Stop",
        "last_assistant_message": "hello world",
    }
    r = _run_hook("hooks/llm_wiki_memory.sh", json.dumps(payload) + "\n", hook_env)
    assert r.returncode == 0, r.stderr + r.stdout
    assert (vault / ".current-session").read_text(encoding="utf-8").strip() == "test-abc-hook"
    memdir = vault / "raw" / "memory"
    assert any(memdir.glob("*.md")), "memory log should create or update a session file"


def test_hook_memory_post_compact_save(hook_env: dict[str, str]) -> None:
    vault = Path(hook_env["LLM_WIKI_VAULT"])
    payload = {
        "session_id": "test-def-hook",
        "hook_event_name": "PostCompact",
        "compact_summary": "Discussed auth",
    }
    r = _run_hook("hooks/llm_wiki_memory.sh", json.dumps(payload) + "\n", hook_env)
    assert r.returncode == 0, r.stderr + r.stdout
    assert any((vault / "raw" / "memory").glob("*.md"))


def test_hook_memory_session_end(hook_env: dict[str, str]) -> None:
    vault = Path(hook_env["LLM_WIKI_VAULT"])
    payload = {
        "session_id": "test-ghi-hook",
        "hook_event_name": "SessionEnd",
    }
    r = _run_hook("hooks/llm_wiki_memory.sh", json.dumps(payload) + "\n", hook_env)
    assert r.returncode == 0, r.stderr + r.stdout
    assert any((vault / "raw" / "memory").glob("*.md"))


def test_hook_precompact_exits_zero(hook_env: dict[str, str]) -> None:
    r = _run_hook("hooks/llm_wiki_precompact.sh", None, hook_env)
    assert r.returncode == 0, r.stderr + r.stdout


def test_hook_stop_exits_zero(hook_env: dict[str, str]) -> None:
    r = _run_hook("hooks/llm_wiki_stop.sh", None, hook_env)
    assert r.returncode == 0, r.stderr + r.stdout


_DISCOVERY_HOOKS = [
    "hooks/llm_wiki_precompact.sh",
    "hooks/llm_wiki_stop.sh",
    "hooks/llm_wiki_memory.sh",
]


def _probe_vault_discovery(script: str, cwd: Path, env: dict[str, str]) -> str:
    """Source the hook's shared preamble and print what it resolves."""
    common = REPO / "hooks" / "_common.sh"
    probe = f'. "{common}"; llm_wiki_find_vault || true'
    r = subprocess.run(
        ["bash", "-c", probe],
        cwd=str(cwd),
        env={**os.environ, **env, "PATH": os.environ.get("PATH", "")},
        capture_output=True,
        text=True,
    )
    return r.stdout.strip()


def test_bare_wiki_root_layout_is_discovered(tmp_path: Path) -> None:
    """A vault laid out as a bare directory is discovered."""
    vault = tmp_path / "myvault"
    (vault / "wiki").mkdir(parents=True)
    (vault / "config.json").write_text('{"wiki_root": "wiki"}', encoding="utf-8")
    nested = vault / "wiki"
    env = {"LLM_WIKI_VAULT": "", "HOME": str(tmp_path / "home")}
    (tmp_path / "home").mkdir()
    assert _probe_vault_discovery("_common.sh", nested, env) == str(vault)


def test_nested_llm_wiki_layout_is_discovered(tmp_path: Path) -> None:
    project = tmp_path / "project"
    (project / "llm-wiki").mkdir(parents=True)
    (project / "llm-wiki" / "config.json").write_text("{}", encoding="utf-8")
    (project / "src").mkdir()
    env = {"LLM_WIKI_VAULT": "", "HOME": str(tmp_path / "home")}
    (tmp_path / "home").mkdir()
    got = _probe_vault_discovery("_common.sh", project / "src", env)
    assert got == str(project / "llm-wiki")


def test_env_var_wins_over_the_walk(tmp_path: Path) -> None:
    explicit = tmp_path / "explicit"
    explicit.mkdir()
    project = tmp_path / "project"
    (project / "llm-wiki").mkdir(parents=True)
    (project / "llm-wiki" / "config.json").write_text("{}", encoding="utf-8")
    env = {"LLM_WIKI_VAULT": str(explicit), "HOME": str(tmp_path / "home")}
    (tmp_path / "home").mkdir()
    assert _probe_vault_discovery("_common.sh", project, env) == str(explicit)


def test_no_vault_resolves_to_nothing(tmp_path: Path) -> None:
    env = {"LLM_WIKI_VAULT": "", "HOME": str(tmp_path / "home")}
    (tmp_path / "home").mkdir()
    assert _probe_vault_discovery("_common.sh", tmp_path, env) == ""


@pytest.mark.parametrize("script", _DISCOVERY_HOOKS)
def test_all_hooks_share_one_discovery_implementation(script: str) -> None:
    """No hook may reintroduce its own copy of the walk."""
    src = (REPO / script).read_text(encoding="utf-8")
    assert "_llm_wiki_find_vault() {" not in src, f"{script} redefines discovery"
    assert "llm_wiki_find_vault" in src, f"{script} does not use the shared helper"
    assert "_common.sh" in src


@pytest.mark.parametrize("script", _DISCOVERY_HOOKS)
def test_hooks_exit_zero_without_a_vault(script: str, tmp_path: Path) -> None:
    """A hook must never interrupt Claude, even with nothing configured."""
    env = {**os.environ, "LLM_WIKI_VAULT": "", "HOME": str(tmp_path)}
    env.pop("CLAUDE_PLUGIN_ROOT", None)
    env.pop("CURSOR_PLUGIN_ROOT", None)
    r = subprocess.run(
        ["bash", str(REPO / script)],
        cwd=str(tmp_path),
        input="{}\n",
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr


def test_session_cleanup_pattern_ignores_sibling_checkouts(tmp_path: Path) -> None:
    root = tmp_path / "my.plugin+x"
    root.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "pkill.log"
    fake = bin_dir / "pkill"
    fake.write_text(f'#!/bin/sh\nprintf "%s\\n" "$3" >> "{log}"\n', encoding="utf-8")
    fake.chmod(0o755)
    env = {
        **os.environ,
        "LLM_WIKI_CLEANUP_NPX": "1",
        "CLAUDE_PLUGIN_ROOT": str(root),
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
    }
    subprocess.run(
        ["bash", str(REPO / "hooks" / "llm_wiki_session_cleanup.sh")], env=env, check=True
    )
    npx_pattern = log.read_text(encoding="utf-8").splitlines()[0]

    def matches(command: str) -> bool:
        probe = subprocess.run(["grep", "-E", npx_pattern], input=command, text=True)
        return probe.returncode == 0

    real = str(root.resolve())
    assert matches(f"npx {real}/run")
    assert matches(f"npx run {real}")
    assert not matches(f"npx {real}-other/run")
    assert not matches(f"npx {real.replace('.', 'X').replace('+', 'Y')}/run")

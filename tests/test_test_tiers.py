"""The optional test tiers must stay described in exactly one place.

``RUN_CODEX_SKILL_EVALS`` (gated + documented, but with no CLI flag) and
``RUN_RERANK_SMOKE`` (a paid tier with no marker and no banner line) both drifted
out of reach because nothing asserted the five call sites agreed. These tests are
that assertion.
"""

from __future__ import annotations

import argparse
import configparser
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from cli.parser import build_parser
from lib.test_tiers import TIERS, Tier, env_truthy, gate_tier


def _pytest_ini_markers() -> dict[str, str]:
    cp = configparser.ConfigParser()
    cp.read(REPO / "pytest.ini", encoding="utf-8")
    out: dict[str, str] = {}
    for line in cp["pytest"]["markers"].splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, _, desc = line.partition(":")
        out[name.strip()] = desc.strip()
    return out


def _smoke_test_parser() -> argparse.ArgumentParser:
    """The real ``smoke-test`` subparser out of ``build_parser()``."""
    parser = build_parser()
    subactions = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]  # noqa: SLF001
    assert subactions, "build_parser() has no subcommands"
    choices = subactions[0].choices
    assert "smoke-test" in choices, "build_parser() has no smoke-test subcommand"
    return choices["smoke-test"]


def _smoke_test_option_strings() -> set[str]:
    return {opt for action in _smoke_test_parser()._actions for opt in action.option_strings}  # noqa: SLF001


def test_tiers_are_unique() -> None:
    for field in ("marker", "env", "flag", "dest"):
        values = [getattr(t, field) for t in TIERS]
        assert len(values) == len(set(values)), f"duplicate Tier.{field}: {values}"


def test_every_tier_marker_is_registered_in_pytest_ini() -> None:
    """A gate marker pytest does not know about warns (or errors under -W error)."""
    markers = _pytest_ini_markers()
    missing = [t.marker for t in TIERS if t.marker not in markers]
    assert not missing, f"markers missing from pytest.ini: {missing}"


def test_replay_stays_a_selector_not_a_gate() -> None:
    """``replay`` has no env gate and must never become a Tier."""
    markers = _pytest_ini_markers()
    assert "replay" in markers
    assert "replay" not in {t.marker for t in TIERS}
    assert "selector" in markers["replay"]


def test_every_tier_flag_exists_on_the_smoke_test_subparser() -> None:
    """This is the check whose absence let ``codex`` and ``rerank`` drift."""
    options = _smoke_test_option_strings()
    missing = [t.flag for t in TIERS if t.flag not in options]
    assert not missing, f"smoke-test is missing tier flags: {missing}"


def test_pre_existing_smoke_test_flags_keep_their_meaning() -> None:
    """``--network`` / ``--claude`` / ``--browser`` are in CI and docs; do not repurpose."""
    by_flag = {t.flag: t for t in TIERS}
    assert by_flag["--network"].env == "RUN_NETWORK_TESTS"
    assert by_flag["--claude"].env == "RUN_CLAUDE_TESTS"
    assert by_flag["--browser"].env == "RUN_BROWSER_TESTS"
    assert by_flag["--codex"].env == "RUN_CODEX_SKILL_EVALS"
    assert by_flag["--rerank-smoke"].env == "RUN_RERANK_SMOKE"


def test_smoke_test_flags_set_the_matching_env_vars() -> None:
    from lib.test_tiers import tier_env_overrides

    args = _smoke_test_parser().parse_args([t.flag for t in TIERS])
    assert tier_env_overrides(args) == {t.env: "1" for t in TIERS}
    off = _smoke_test_parser().parse_args([])
    assert tier_env_overrides(off) == {}


def test_env_truthy_accepts_only_the_documented_values() -> None:
    for value in ("1", "true", "TRUE", "yes", "Yes"):
        assert env_truthy("X", {"X": value})
    for value in ("", "0", "no", "false", "on"):
        assert not env_truthy("X", {"X": value})
    assert not env_truthy("X", {})


# ---------------------------------------------------------------------------
# The actual bug: an *enabled* tier whose tool is missing must not pass green.
# ---------------------------------------------------------------------------


def test_tier_off_skips() -> None:
    tier = TIERS[0]
    decision = gate_tier(tier, {})
    assert decision is not None
    action, reason = decision
    assert action == "skip"
    assert tier.env in reason
    assert tier.flag in reason


def test_enabled_tier_with_missing_executable_fails_not_skips(monkeypatch: pytest.MonkeyPatch) -> None:
    tier = Tier(
        marker="fake_tier",
        env="RUN_FAKE_TIER",
        flag="--fake-tier",
        label="Fake tier",
        help="help",
        notice="notice",
        requires_exe=("definitely-not-a-real-binary",),
    )
    monkeypatch.setattr(shutil, "which", lambda _name, *a, **k: None)
    decision = gate_tier(tier, {"RUN_FAKE_TIER": "1"})
    assert decision is not None
    action, reason = decision
    assert action == "fail", "an enabled tier with a missing tool must fail, not skip"
    assert "definitely-not-a-real-binary" in reason


def test_enabled_tier_with_missing_module_fails_not_skips() -> None:
    tier = Tier(
        marker="fake_tier",
        env="RUN_FAKE_TIER",
        flag="--fake-tier",
        label="Fake tier",
        help="help",
        notice="notice",
        requires_module=("llm_wiki_module_that_does_not_exist",),
    )
    decision = gate_tier(tier, {"RUN_FAKE_TIER": "1"})
    assert decision is not None
    assert decision[0] == "fail"
    assert "llm_wiki_module_that_does_not_exist" in decision[1]


def test_enabled_tier_with_satisfied_requirements_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    tier = Tier(
        marker="fake_tier",
        env="RUN_FAKE_TIER",
        flag="--fake-tier",
        label="Fake tier",
        help="help",
        notice="notice",
        requires_exe=("some-binary",),
        requires_module=("json",),
    )
    monkeypatch.setattr(shutil, "which", lambda _name, *a, **k: "/usr/bin/some-binary")
    assert gate_tier(tier, {"RUN_FAKE_TIER": "1"}) is None


def test_claude_tier_would_fail_when_claude_cli_is_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    """The concrete CI shape: skill-evals.yml sets RUN_CLAUDE_TESTS=1 but npm's
    global bin dir may be off PATH — the job used to be green with zero evals."""
    claude = next(t for t in TIERS if t.marker == "claude")
    monkeypatch.setattr(shutil, "which", lambda _name, *a, **k: None)
    decision = gate_tier(claude, {"RUN_CLAUDE_TESTS": "1"})
    assert decision is not None and decision[0] == "fail"
    assert "claude" in decision[1]


def test_requires_module_never_imports_the_module(monkeypatch: pytest.MonkeyPatch) -> None:
    """Checking an off tier's requirement must not pay Playwright's import cost."""
    import builtins

    real_import = builtins.__import__

    def _boom(name: str, *args: Any, **kwargs: Any) -> Any:
        if name.split(".")[0] == "playwright":
            raise AssertionError("requires_module must use find_spec, not import")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _boom)
    browser = next(t for t in TIERS if t.marker == "browser")
    assert browser.requires_module == ("playwright",)
    browser.missing_requirements()  # _boom fires if this imports rather than find_spec's


# ---------------------------------------------------------------------------
# Banner: both call sites render from the same table.
# ---------------------------------------------------------------------------


def test_cost_notice_lines_cover_every_enabled_tier() -> None:
    from lib.test_tiers import cost_notice_lines

    env = {t.env: "1" for t in TIERS}
    lines = cost_notice_lines("llm-wiki pytest: ", env)
    assert len(lines) == len(TIERS)
    for tier in TIERS:
        assert any(tier.env in line for line in lines), f"{tier.env} missing from banner"
    assert not cost_notice_lines("llm-wiki pytest: ", {})


def test_rerank_smoke_is_in_the_cost_banner() -> None:
    """It makes paid Anthropic calls and used to be invisible to both banners."""
    from lib.test_tiers import cost_notice_lines

    lines = cost_notice_lines("llm-wiki smoke-test: ", {"RUN_RERANK_SMOKE": "1"})
    assert lines == [
        "llm-wiki smoke-test: RUN_RERANK_SMOKE=1 — benchmark rerank; paid Anthropic API and/or Claude CLI usage."
    ]


def test_minimal_skill_evals_stays_in_the_banner() -> None:
    from lib.test_tiers import cost_notice_lines

    lines = cost_notice_lines("llm-wiki pytest: ", {"RUN_MINIMAL_SKILL_EVALS": "1"})
    assert len(lines) == 1
    assert "RUN_MINIMAL_SKILL_EVALS=1" in lines[0]


# ---------------------------------------------------------------------------
# End-to-end: conftest's pytest_runtest_setup really fails (not skips).
# ---------------------------------------------------------------------------


def test_conftest_fails_an_enabled_tier_whose_tool_is_missing(tmp_path: Path) -> None:
    """Run the real suite's codex tier with an empty PATH.

    Before the tier table this exact shape went green with zero tests executed:
    the env var was set, ``codex`` was not on PATH, and the fixture skipped.
    """
    import os
    import subprocess

    empty_bin = tmp_path / "empty-bin"
    empty_bin.mkdir()
    env = dict(os.environ)
    env["RUN_CODEX_SKILL_EVALS"] = "1"
    env["PATH"] = str(empty_bin)
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_skill_evals_codex.py"],
        cwd=str(REPO),
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    out = r.stdout + r.stderr
    # ``pytest.fail`` raised from ``pytest_runtest_setup`` is reported as an
    # ERROR (pytest's classification for a broken environment) -- loud and
    # non-zero, which is the whole point. What must NOT happen is a skip.
    assert r.returncode != 0, f"enabled tier with no codex CLI passed green:\n{out}"
    assert "error" in out.lower(), out
    assert "skipped" not in out, f"enabled tier skipped instead of failing:\n{out}"
    assert "RUN_CODEX_SKILL_EVALS=1 enables @pytest.mark.codex_skill_eval" in out, out

"""Rerank availability must be observed, not guessed.

`_resolve_auto_invoke` checks `shutil.which` before picking a CLI, but an
*explicit* `invoke: claude_cli` skipped that check, so `can_run` was True on a
host without the binary. The run then recorded `llm_invoked: true` for a rerank
that raised OSError and fell straight back to the input order — and failure
bucket "L" ("LLM/env cannot run") became unreachable in exactly the case it
exists to describe.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from benchmarks.bench_harness import rerank_backend_available  # noqa: E402
from benchmarks.lme_bench import _classify_lme_failure  # noqa: E402


@pytest.mark.parametrize("invoke", ["claude_cli", "codex_cli"])
def test_cli_backends_require_the_binary(invoke: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda _n: None)
    assert rerank_backend_available(invoke) is False


@pytest.mark.parametrize("invoke", ["claude_cli", "codex_cli"])
def test_cli_backends_available_when_binary_present(
    invoke: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("shutil.which", lambda n: f"/usr/bin/{n}")
    assert rerank_backend_available(invoke) is True


def test_api_backends_require_a_key() -> None:
    assert rerank_backend_available("anthropic_api") is False
    assert rerank_backend_available("anthropic_api", api_key="sk-x") is True
    assert rerank_backend_available("openai_api") is False
    assert rerank_backend_available("openai_api", api_key="sk-x") is True


def test_custom_cli_requires_a_resolvable_argv0(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda _n: None)
    assert rerank_backend_available("custom_cli", cli_argv=[]) is False
    assert rerank_backend_available("custom_cli", cli_argv=None) is False
    assert rerank_backend_available("custom_cli", cli_argv=["nope-not-real"]) is False


def test_custom_cli_accepts_an_absolute_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda _n: None)
    exe = tmp_path / "runner"
    exe.write_text("#!/bin/sh\n", encoding="utf-8")
    assert rerank_backend_available("custom_cli", cli_argv=[str(exe)]) is True


def test_unknown_backend_is_unavailable() -> None:
    assert rerank_backend_available("telepathy") is False
    assert rerank_backend_available("") is False


class TestFailureBuckets:
    def test_bucket_L_is_reachable_when_the_backend_cannot_run(self) -> None:
        assert _classify_lme_failure(
            {"g"}, True, False, want_llm=True, can_run=False, env_on=True
        ) == "L"

    def test_a_hit_has_no_bucket(self) -> None:
        assert _classify_lme_failure(
            {"g"}, True, True, want_llm=True, can_run=False, env_on=True
        ) == ""

    def test_pool_miss_takes_precedence_over_rank_miss(self) -> None:
        assert _classify_lme_failure(
            {"g"}, False, False, want_llm=False, can_run=True, env_on=False
        ) == "P"

    def test_multi_gold_is_distinguished_from_rank_miss(self) -> None:
        assert _classify_lme_failure(
            {"a", "b"}, True, False, want_llm=False, can_run=True, env_on=False
        ) == "M"
        assert _classify_lme_failure(
            {"a"}, True, False, want_llm=False, can_run=True, env_on=False
        ) == "R"

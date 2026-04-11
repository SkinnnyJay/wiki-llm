# tests/test_skill_evals.py
"""Agent skill smoke tests via **Claude Code** CLI (`claude -p`). Gated: ``RUN_CLAUDE_TESTS=1``.

Scenarios: ``skill_eval_cases.SKILL_EVALS`` (shared with ``test_skill_evals_codex.py``).
Optional Codex mirror: ``test_skill_evals_codex.py`` + ``RUN_CODEX_SKILL_EVALS=1``.
"""

from __future__ import annotations

import pytest

from tests.skill_eval_cases import SKILL_EVALS


@pytest.mark.claude
@pytest.mark.parametrize("case", SKILL_EVALS, ids=lambda c: c["skill"])
def test_skill_eval_smoke(case, seeded_vault, claude_runner):
    """Loose keyword checks on stdout — review failures as model drift, not hard bugs."""
    r = claude_runner(
        prompt=case["prompt"],
        vault=seeded_vault,
        budget_usd=case.get("budget_usd"),
        timeout=case["timeout"],
        output_format="text",
    )
    assert r.returncode == 0, r.stderr + r.stdout
    out = (r.stdout or "") + (r.stderr or "")
    for kw in case.get("check_output", []):
        if not kw:
            continue
        assert kw.lower() in out.lower(), f"expected {kw!r} in output for {case['skill']}"
    for path, should_exist in case.get("check_files", []):
        assert (seeded_vault / path).exists() == should_exist

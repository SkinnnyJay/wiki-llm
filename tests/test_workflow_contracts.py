"""GitHub Actions expression contracts that CI itself cannot report on.

`secrets` is not among the contexts available to a job-level or step-level `if:`
(only github, needs, vars, inputs). Using it there is not a wrong branch — the
whole workflow fails to parse, so every run is a zero-second failure with no
jobs, and the workflow name never resolves. `skill-evals.yml` shipped that way
and never executed a single job.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml", reason="pyyaml not installed")

REPO = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((REPO / ".github" / "workflows").glob("*.yml"))

_SECRETS_REF = re.compile(r"\bsecrets\s*\.")


def _iter_if_expressions(doc: dict) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for job_id, job in (doc.get("jobs") or {}).items():
        if not isinstance(job, dict):
            continue
        if "if" in job:
            found.append((f"jobs.{job_id}.if", str(job["if"])))
        for i, step in enumerate(job.get("steps") or []):
            if isinstance(step, dict) and "if" in step:
                found.append((f"jobs.{job_id}.steps[{i}].if", str(step["if"])))
    return found


def test_workflows_exist() -> None:
    assert WORKFLOWS, "no workflows found"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_workflow_parses(path: Path) -> None:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(doc, dict) and doc.get("jobs"), f"{path.name} has no jobs"
    assert doc.get("name"), f"{path.name} must declare a name"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_no_secrets_context_in_if_expressions(path: Path) -> None:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    offenders = [
        f"{path.name} {loc}: {expr}"
        for loc, expr in _iter_if_expressions(doc)
        if _SECRETS_REF.search(expr)
    ]
    assert not offenders, (
        "`secrets` is unavailable in an `if:` context and makes the workflow "
        "fail to parse. Read it via `env:` in a gate job and branch on "
        "`needs.<job>.outputs.*` instead.\n" + "\n".join(offenders)
    )


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_job_needs_reference_real_jobs(path: Path) -> None:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    jobs = doc.get("jobs") or {}
    for job_id, job in jobs.items():
        needs = job.get("needs") if isinstance(job, dict) else None
        if not needs:
            continue
        for dep in [needs] if isinstance(needs, str) else needs:
            assert dep in jobs, f"{path.name}: jobs.{job_id}.needs unknown job '{dep}'"

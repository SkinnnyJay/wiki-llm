"""Single source of truth for the optional (opt-in) pytest tiers.

Every optional tier is one row in :data:`TIERS`: the pytest marker that selects
it, the environment variable that enables it, the ``llm-wiki smoke-test`` flag
that sets that variable, the stderr cost notice, and the requirements the tier
needs in order to actually execute.

Consumers:

* ``tests/conftest.py`` — gating in ``pytest_runtest_setup`` + the session banner
* ``scripts/lib/self_check.py`` — ``smoke-test`` flag→env mapping + the same banner
* ``scripts/cli/parsers/maintenance.py`` — generates the ``smoke-test`` flags
* ``pytest.ini`` — must register every :attr:`Tier.marker`

``replay`` is deliberately **not** a tier. It has no env gate and runs by
default; it exists only as a ``pytest -m replay`` selector (``smoke-test
--replay``), so it stays hand-written in ``pytest.ini`` and ``parsers/maintenance.py``.

**Requirements are checked, not skipped over.** A tier that is switched *on*
but whose tool is missing must fail loudly: otherwise a CI job that
exports ``RUN_CLAUDE_TESTS=1`` with no ``claude`` on ``PATH`` would pass having
executed nothing. :func:`gate_tier` returns ``("fail", …)`` for that case
and ``("skip", …)`` only when the tier is genuinely off.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import IO

from lib import choices
from lib.choices import CLAUDE, NETWORK, SKIP
from lib.text_formats import TRUE_TEXT

TRUTHY = ("1", TRUE_TEXT, "yes")


def env_truthy(name: str, env: Mapping[str, str] | None = None) -> bool:
    """The one truthiness predicate for ``RUN_*`` switches."""
    src = os.environ if env is None else env
    return (src.get(name) or "").lower() in TRUTHY


def _module_present(name: str) -> bool:
    """``True`` if *name* is importable — without importing it.

    ``find_spec`` keeps an off tier from paying (e.g.) Playwright's import cost.
    """
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


@dataclass(frozen=True)
class Tier:
    """One opt-in test tier."""

    marker: str
    env: str
    flag: str
    label: str
    help: str
    notice: str
    requires_exe: tuple[str, ...] = ()
    requires_module: tuple[str, ...] = ()

    @property
    def dest(self) -> str:
        """argparse destination for :attr:`flag` (``--rerank-smoke`` → ``rerank_smoke``)."""
        return self.flag.lstrip("-").replace("-", "_")

    def enabled(self, env: Mapping[str, str] | None = None) -> bool:
        return env_truthy(self.env, env)

    def missing_requirements(self) -> list[str]:
        """Requirements this tier needs that are not available here."""
        missing = [
            f"executable {exe!r} (not on PATH)"
            for exe in self.requires_exe
            if not shutil.which(exe)
        ]
        missing += [
            f"module {mod!r} (not importable)"
            for mod in self.requires_module
            if not _module_present(mod)
        ]
        return missing


TIERS: tuple[Tier, ...] = (
    Tier(
        marker=NETWORK,
        env="RUN_NETWORK_TESTS",
        flag="--network",
        label="Network tests",
        help=(
            "Enable network tests (sets RUN_NETWORK_TESTS=1 for tests marked @pytest.mark.network)"
        ),
        notice="RUN_NETWORK_TESTS=1 — external HTTPS/network may be used.",
    ),
    Tier(
        marker=CLAUDE,
        env="RUN_CLAUDE_TESTS",
        flag="--claude",
        label="Claude tests",
        help="Enable Claude CLI tests (sets RUN_CLAUDE_TESTS=1; e.g. claude plugin validate)",
        notice="RUN_CLAUDE_TESTS=1 — Claude CLI; subscription or API usage may apply.",
        requires_exe=(CLAUDE,),
    ),
    Tier(
        marker="codex_skill_eval",
        env="RUN_CODEX_SKILL_EVALS",
        flag="--codex",
        label="Codex skill evals",
        help=(
            "Enable Codex CLI skill evals (sets RUN_CODEX_SKILL_EVALS=1; "
            "@pytest.mark.codex_skill_eval)"
        ),
        notice="RUN_CODEX_SKILL_EVALS=1 — Codex CLI; API usage may apply.",
        requires_exe=("codex",),
    ),
    Tier(
        marker="browser",
        env="RUN_BROWSER_TESTS",
        flag="--browser",
        label="Browser tests",
        help=(
            "Enable Playwright viewer smoke tests (sets RUN_BROWSER_TESTS=1; @pytest.mark.browser)"
        ),
        notice="RUN_BROWSER_TESTS=1 — Playwright (local browser; not an LLM).",
        requires_module=("playwright",),
    ),
    Tier(
        marker="rerank_smoke",
        env="RUN_RERANK_SMOKE",
        flag="--rerank-smoke",
        label="Rerank LLM smoke tests",
        help=(
            "Enable benchmark LLM rerank smoke tests (sets RUN_RERANK_SMOKE=1; "
            "@pytest.mark.rerank_smoke)"
        ),
        notice="RUN_RERANK_SMOKE=1 — benchmark rerank; paid Anthropic API and/or Claude CLI usage.",
    ),
)

EXTRA_COST_NOTICES: tuple[tuple[str, str], ...] = (
    (
        "RUN_MINIMAL_SKILL_EVALS",
        (
            "RUN_MINIMAL_SKILL_EVALS=1 — only core "
            "wiki-query/wiki-status/wiki-session-memory skill evals."
        ),
    ),
)


def gate_tier(tier: Tier, env: Mapping[str, str] | None = None) -> tuple[str, str] | None:
    """Decide whether a test carrying *tier*'s marker may run.

    Returns ``None`` to run, ``("skip", reason)`` when the tier is off, and
    ``("fail", reason)`` when the tier is on but cannot actually execute.
    """
    if not tier.enabled(env):
        return (
            SKIP,
            f"{tier.label} off (set {tier.env}=1 or: llm-wiki smoke-test {tier.flag})",
        )
    missing = tier.missing_requirements()
    if missing:
        return (
            "fail",
            f"{tier.env}=1 enables @pytest.mark.{tier.marker}, but this tier cannot run: "
            + "; ".join(missing)
            + (
                ". An enabled tier must not pass by skipping — install the requirement or "
                f"unset {tier.env}."
            ),
        )
    return None


def cost_notice_lines(prefix: str, env: Mapping[str, str] | None = None) -> list[str]:
    """Banner lines for every cost-bearing switch currently enabled."""
    src = os.environ if env is None else env
    lines = [f"{prefix}{t.notice}" for t in TIERS if env_truthy(t.env, src)]
    lines += [f"{prefix}{notice}" for name, notice in EXTRA_COST_NOTICES if env_truthy(name, src)]
    return lines


def print_cost_notices(
    prefix: str,
    env: Mapping[str, str] | None = None,
    stream: IO[str] | None = None,
) -> None:
    """One-time notice when expensive / external tiers are enabled."""
    out = sys.stderr if stream is None else stream
    lines = cost_notice_lines(prefix, env)
    if not lines:
        return
    print("---", file=out)
    for line in lines:
        print(line, file=out)
    print("---", file=out)


def add_tier_flags(parser: object) -> None:
    """Add one ``--<flag>`` store_true per tier to an argparse parser."""
    for tier in TIERS:
        parser.add_argument(tier.flag, action=choices.STORE_TRUE, help=tier.help)  # type: ignore[attr-defined]


def tier_env_overrides(args: object) -> dict[str, str]:
    """``{env_var: "1"}`` for every tier flag set on *args*."""
    return {t.env: "1" for t in TIERS if getattr(args, t.dest, False)}

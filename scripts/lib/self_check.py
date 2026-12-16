"""`llm-wiki check` and `llm-wiki smoke-test` — plugin health without an LLM."""

from __future__ import annotations

import compileall
import os
import shutil
import subprocess
import sys

from lib.choices import CLAUDE, VALIDATE
from lib.config_loader import load_config
from lib.environment import PYTHONPATH_ENV
from lib.fields import VAULT
from lib.layout import CONFIG_FILE, SCRIPTS_DIR, TESTS
from lib.paths import plugin_root, resolve_vault
from lib.test_tiers import TIERS, print_cost_notices, tier_env_overrides


def cmd_check(args) -> int:
    """
    Fast deterministic checks: vault config readable, optional plugin-repo agent-doc
    sync verification + compileall.
    Always prints pointers to smoke-test and per-command ## Smoke check sections.
    """
    vault = resolve_vault(override=getattr(args, VAULT, None))
    errs = 0
    cfg_path = vault / CONFIG_FILE
    if cfg_path.is_file():
        try:
            load_config(vault)
        except Exception as e:
            print(f"config error ({cfg_path}): {e}", file=sys.stderr)
            errs += 1
    else:
        print(f"Note: no config at {cfg_path} — run: llm-wiki setup", file=sys.stderr)

    if getattr(args, "plugin_repo", False):
        errs += _plugin_repo_errors()

    claude = shutil.which(CLAUDE)
    if claude and getattr(args, "claude_validate", False):
        errs += _claude_validate_errors(claude)

    _print_next_steps()
    return 1 if errs else 0


def _plugin_repo_errors() -> int:
    """Agent-doc sync verification and compileall on the plugin checkout."""
    errs = 0
    root = plugin_root()
    from lib.agent_docs import verify_agent_docs

    if verify_agent_docs(root, quiet=True) != 0:
        errs += 1
    scripts = root / SCRIPTS_DIR
    if scripts.is_dir():
        ok = compileall.compile_dir(str(scripts), quiet=1, maxlevels=16)
        if not ok:
            print("compileall reported failures under scripts/", file=sys.stderr)
            errs += 1
    else:
        print(f"Missing scripts dir: {scripts}", file=sys.stderr)
        errs += 1
    return errs


def _claude_validate_errors(claude: str) -> int:
    root = plugin_root()
    r = subprocess.run(
        [claude, "plugin", VALIDATE, str(root)],
        cwd=str(root),
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        print(r.stdout or "", end="")
        print(r.stderr or "", end="", file=sys.stderr)
        return 1
    print("claude plugin validate: OK")
    return 0


def _print_next_steps() -> None:
    print()
    print("Next steps:")
    print(
        "  llm-wiki sync-agent-docs --check # verify AGENTS.md / rules match docs/AGENTS.shared.md"
    )
    print("  llm-wiki smoke-test              # full pytest (offline by default)")
    print("  llm-wiki smoke-test --replay     # only replay tests (@pytest.mark.replay)")
    for tier in TIERS:
        print(f"{'  llm-wiki smoke-test ' + tier.flag:<34} # also run {tier.label} ({tier.env}=1)")
    print(
        "  llm-wiki test-report             # executable CLI + vault + doc harvest "
        "(PASS/FAIL table)"
    )
    print(
        "  Each commands/*.md and skills/*/SKILL.md has a ## Smoke check section (CLI + "
        "agent prompt)."
    )


def cmd_smoke_test(args) -> int:
    """Run pytest (and thus contract + CLI + vault tests) from plugin root."""
    root = plugin_root()
    tests_dir = root / TESTS
    if not tests_dir.is_dir():
        print(f"Missing tests directory: {tests_dir}", file=sys.stderr)
        return 1

    cmd: list[str] = [sys.executable, "-m", "pytest"]
    if getattr(args, "only_contracts", False):
        cmd.append(str(tests_dir / "plugin_contracts.test.py"))
    elif getattr(args, "replay", False):
        cmd.extend([str(tests_dir), "-m", "replay"])
    else:
        cmd.append(str(tests_dir))
    if getattr(args, "verbose", False):
        cmd.append("-v")
    extra = list(getattr(args, "pytest_args", None) or [])
    if extra and extra[0] == "--":
        extra = extra[1:]
    cmd.extend(extra)

    env = os.environ.copy()
    env.update(tier_env_overrides(args))
    pscripts = str(root / SCRIPTS_DIR)
    prev = env.get(PYTHONPATH_ENV, "")
    env[PYTHONPATH_ENV] = pscripts if not prev else f"{pscripts}{os.pathsep}{prev}"

    print_cost_notices("llm-wiki smoke-test: ", env)
    print("Running:", " ".join(cmd), file=sys.stderr)
    return subprocess.call(cmd, cwd=str(root), env=env)

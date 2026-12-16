"""Report rows that need no vault: compile, CLI help, skills, network, claude."""

from __future__ import annotations

import shutil
import time
import urllib.error
import urllib.request
from http import HTTPStatus
from pathlib import Path

from lib import fields
from lib.choices import CLAUDE, NETWORK, SCAN, SECURITY, VALIDATE
from lib.config_keys import INTEGRATIONS
from lib.fields import NAME, STATUS
from lib.layout import SCRIPTS_DIR
from lib.sitegen import _simple_frontmatter
from lib.test_report_rows import CommandRunner, ReportRow, elapsed_ms
from lib.text_formats import DECODE_REPLACE, UTF8

_NESTED_HELP = (
    [INTEGRATIONS, STATUS],
    ["git", STATUS],
    ["raw", VALIDATE],
    [SECURITY, SCAN],
)


def compileall_row(root: Path) -> ReportRow:
    import compileall

    t0 = time.perf_counter()
    cok = compileall.compile_dir(str(root / SCRIPTS_DIR), quiet=1, maxlevels=16)
    return ReportRow(
        "script.compileall",
        SCRIPTS_DIR,
        "compileall scripts/",
        cok,
        elapsed_ms(t0),
        "" if cok else "compileall reported failure",
    )


def cli_help_rows(runner: CommandRunner, py: str, llm: Path, subs: list[str]) -> list[ReportRow]:
    rows = [
        runner.row(f"cli.help.{sub}", "cli", f"{sub} --help", [py, str(llm), sub, "--help"])
        for sub in subs
    ]
    rows.extend(
        runner.row(
            f"cli.help.{'_'.join(parts)}",
            "cli",
            " ".join(parts) + " --help",
            [py, str(llm), *parts, "--help"],
        )
        for parts in _NESTED_HELP
    )
    return rows


def skill_rows(root: Path) -> list[ReportRow]:
    rows: list[ReportRow] = []
    for skill_md in sorted((root / "skills").glob("*/SKILL.md")):
        t0 = time.perf_counter()
        text = skill_md.read_text(encoding=UTF8, errors=DECODE_REPLACE)
        fm, _ = _simple_frontmatter(text)
        ok = bool(fm.get(NAME) and fm.get(fields.DESCRIPTION))
        sid = skill_md.parent.name
        rows.append(
            ReportRow(
                f"skill.{sid}.frontmatter",
                "skill",
                sid,
                ok,
                elapsed_ms(t0),
                "" if ok else "missing name/description",
            )
        )
    return rows


def network_row() -> ReportRow:
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(
            "https://example.com", headers={"User-Agent": "llm-wiki-test-report"}
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            ok = resp.status == HTTPStatus.OK
        detail = ""
    except (urllib.error.URLError, OSError) as e:
        ok = False
        detail = str(e)[:200]
    return ReportRow(
        "network.example_com",
        NETWORK,
        "GET https://example.com",
        ok,
        elapsed_ms(t0),
        detail,
    )


def claude_validate_row(runner: CommandRunner) -> ReportRow:
    claude = shutil.which(CLAUDE)
    if claude:
        return runner.row(
            "claude.plugin_validate",
            CLAUDE,
            "claude plugin validate <repo>",
            [claude, "plugin", VALIDATE, str(runner.root)],
        )
    return ReportRow(
        "claude.plugin_validate",
        CLAUDE,
        "claude plugin validate",
        True,
        0,
        "claude not on PATH",
        skipped=True,
    )

"""Executable integration report: CLI, vault flow, command docs, skill frontmatter — tabular
output."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from lib.paths import plugin_root
from lib.test_report_checks import (
    claude_validate_row,
    cli_help_rows,
    compileall_row,
    network_row,
    skill_rows,
)
from lib.test_report_classify import ARGV_WITH_SUBCOMMAND, _classify_argv
from lib.test_report_output import print_markdown, print_plain, summarize, write_json
from lib.test_report_rows import CommandRunner, ReportRow, _env_with_scripts
from lib.test_report_vault import FENCE, VaultFlow, harvest_llm_wiki_lines

__all__ = [
    "ARGV_WITH_SUBCOMMAND",
    "FENCE",
    "ReportRow",
    "_classify_argv",
    "cmd_test_report",
    "harvest_llm_wiki_lines",
    "run_test_report",
]


def _vault_rows(root: Path, py: str, llm: Path, *, network: bool) -> list[ReportRow]:
    with tempfile.TemporaryDirectory() as td:
        scratch = Path(td)
        (scratch / "proj").mkdir()
        env_v = _env_with_scripts(root)
        env_v["LLM_WIKI_VAULT"] = str(scratch / "proj" / "llm-wiki")
        flow = VaultFlow(CommandRunner(root, env_v), py, llm, scratch)
        return [
            *flow.setup_rows(),
            *flow.ingest_rows(),
            *flow.build_rows(),
            *flow.command_doc_rows(root / "commands", network=network),
        ]


def run_test_report(
    *,
    network: bool = False,
    json_out: Path | None = None,
    markdown: bool = True,
) -> int:
    """Run integration checks; print table; return 0 iff no failures (skips OK)."""
    root = plugin_root()
    py = sys.executable
    llm = root / "scripts" / "llm_wiki.py"

    if str(root / "scripts") not in sys.path:
        sys.path.insert(0, str(root / "scripts"))
    from llm_wiki import build_parser

    from lib.cli_spec import top_level_subcommands

    runner = CommandRunner(root, _env_with_scripts(root))
    rows: list[ReportRow] = [compileall_row(root)]
    subs = sorted(top_level_subcommands(build_parser()))
    rows.extend(cli_help_rows(runner, py, llm, subs))
    rows.extend(_vault_rows(root, py, llm, network=network))
    rows.extend(skill_rows(root))
    if network:
        rows.append(network_row())
    rows.append(claude_validate_row(runner))

    summary = summarize(rows)
    if markdown:
        print_markdown(rows, summary)
    else:
        print_plain(rows, summary)
    if json_out:
        write_json(json_out, rows, summary)
    return 1 if summary["failed"] else 0


def cmd_test_report(args) -> int:
    json_path = Path(args.json) if getattr(args, "json", None) else None
    return run_test_report(
        network=getattr(args, "network", False),
        json_out=json_path,
        markdown=not getattr(args, "plain", False),
    )

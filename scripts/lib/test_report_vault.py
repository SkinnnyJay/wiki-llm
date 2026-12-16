"""Report rows from a throwaway vault: setup flow and the commands quoted in docs."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

from lib.choices import (
    BUILD_SITE,
    COMMAND_DOC,
    FILE,
    FLAG_DRY_RUN,
    FLAG_LIST,
    FLAG_OUT,
    GRAPH,
    INGEST,
    NETWORK,
    RESEARCH_LOOP_COMMAND,
    SKIP,
    VALIDATE,
)
from lib.config_keys import INTEGRATIONS
from lib.fields import STATUS, VAULT
from lib.layout import MARKDOWN_GLOB, PLUGIN_COMMAND_PREFIX, PLUGIN_NAME, PROJECT_DIR, WIKI
from lib.test_report_classify import _classify_argv
from lib.test_report_rows import CommandRunner, ReportRow
from lib.text_formats import DECODE_REPLACE, UTF8

FENCE = re.compile(r"^```(?:bash|sh|zsh)?\s*$([\s\S]*?)^```", re.MULTILINE)


def harvest_llm_wiki_lines(commands_dir: Path) -> list[tuple[str, str]]:
    """(source_file, full line) for each unique llm-wiki line in bash fences."""
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for path in sorted(commands_dir.glob(MARKDOWN_GLOB)):
        text = path.read_text(encoding=UTF8, errors=DECODE_REPLACE)
        for m in FENCE.finditer(text):
            block = m.group(1)
            for line in block.splitlines():
                line = line.strip()
                if line.startswith("bin/llm-wiki "):
                    line = PLUGIN_COMMAND_PREFIX + line[len("bin/llm-wiki ") :]
                if line.startswith(PLUGIN_COMMAND_PREFIX) and line not in seen:
                    seen.add(line)
                    out.append((path.name, line))
    return out


class VaultFlow:
    """Runs llm-wiki commands against one temporary project and vault."""

    def __init__(self, runner: CommandRunner, py: str, llm: Path, scratch: Path) -> None:
        self.runner = runner
        self.cli = [py, str(llm)]
        self.scratch = scratch
        self.proj = scratch / PROJECT_DIR
        self.vault = self.proj / PLUGIN_NAME
        self.sample = self.proj / "note.md"

    def _row(self, rid: str, name: str, argv: list[str]) -> ReportRow:
        return self.runner.row(rid, VAULT, name, [*self.cli, *argv])

    def setup_rows(self) -> list[ReportRow]:
        steps: list[tuple[str, list[str]]] = [
            ("vault.setup", ["setup", "--root", str(self.proj)]),
            ("vault.validate", [VALIDATE]),
            ("vault.ingest_list", [INGEST, FLAG_LIST]),
            ("vault.integrations_status", [INTEGRATIONS, STATUS]),
            ("vault.wake_up", ["wake-up"]),
            ("vault.list_topics", ["list-topics"]),
        ]
        return [self._row(rid, PLUGIN_COMMAND_PREFIX + " ".join(argv), argv) for rid, argv in steps]

    def ingest_rows(self) -> list[ReportRow]:
        self.sample.write_text("# Report note\n\nBody.\n", encoding=UTF8)
        ingest = self._row(
            "vault.ingest_file",
            "ingest file … --out report-note.md",
            [INGEST, FILE, str(self.sample), FLAG_OUT, "report-note.md"],
        )
        if not ingest.ok:
            return [ingest]
        validate = self._row(
            "vault.raw_validate",
            "raw validate report-note.md",
            ["raw", VALIDATE, "report-note.md"],
        )
        return [ingest, validate]

    def build_rows(self) -> list[ReportRow]:
        (self.vault / WIKI / "report.md").write_text("# R\n\n[[index]]\n", encoding=UTF8)
        gout = self.scratch / "graph-out"
        return [
            self._row("vault.build_site", BUILD_SITE, [BUILD_SITE]),
            self._row(
                "vault.validate_wikilinks", "validate --wikilinks", [VALIDATE, "--wikilinks"]
            ),
            self._row("vault.graph", "graph --out <tmp>", [GRAPH, FLAG_OUT, str(gout)]),
            self._row("vault.git_status", "git status", ["git", STATUS]),
            self._row(
                "vault.research_loop_dry",
                "research-loop --dry-run",
                [RESEARCH_LOOP_COMMAND, FLAG_DRY_RUN],
            ),
        ]

    def _command_doc_row(self, fname: str, line: str, *, network: bool) -> ReportRow:
        raw = (
            line[len(PLUGIN_COMMAND_PREFIX) :].strip()
            if line.startswith(PLUGIN_COMMAND_PREFIX)
            else line
        )
        try:
            argv = shlex.split(raw)
        except ValueError as e:
            return ReportRow(f"cmd.{fname}.parse", COMMAND_DOC, line[:80], False, 0, str(e))
        action, reason = _classify_argv(argv, network=network)
        rid = f"cmd.{fname}:{line[:48]}"
        if action in (SKIP, NETWORK):
            return ReportRow(rid, COMMAND_DOC, line[:100], True, 0, reason, skipped=True)
        run_argv = list(argv)
        if action == "rewrite_file":
            run_argv = [INGEST, FILE, str(self.sample), FLAG_OUT, "harvest-copy.md"]
        return self.runner.row(rid, COMMAND_DOC, line[:100], [*self.cli, *run_argv])

    def command_doc_rows(self, commands_dir: Path, *, network: bool) -> list[ReportRow]:
        return [
            self._command_doc_row(fname, line, network=network)
            for fname, line in harvest_llm_wiki_lines(commands_dir)
        ]

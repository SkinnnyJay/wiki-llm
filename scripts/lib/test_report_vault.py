"""Report rows from a throwaway vault: setup flow and the commands quoted in docs."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

from lib.test_report_classify import _classify_argv
from lib.test_report_rows import CommandRunner, ReportRow

FENCE = re.compile(r"^```(?:bash|sh|zsh)?\s*$([\s\S]*?)^```", re.MULTILINE)


def harvest_llm_wiki_lines(commands_dir: Path) -> list[tuple[str, str]]:
    """(source_file, full line) for each unique llm-wiki line in bash fences."""
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for path in sorted(commands_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        for m in FENCE.finditer(text):
            block = m.group(1)
            for line in block.splitlines():
                line = line.strip()
                if line.startswith("bin/llm-wiki "):
                    line = "llm-wiki " + line[len("bin/llm-wiki ") :]
                if line.startswith("llm-wiki ") and line not in seen:
                    seen.add(line)
                    out.append((path.name, line))
    return out


class VaultFlow:
    """Runs llm-wiki commands against one temporary project and vault."""

    def __init__(self, runner: CommandRunner, py: str, llm: Path, scratch: Path) -> None:
        self.runner = runner
        self.cli = [py, str(llm)]
        self.scratch = scratch
        self.proj = scratch / "proj"
        self.vault = self.proj / "llm-wiki"
        self.sample = self.proj / "note.md"

    def _row(self, rid: str, name: str, argv: list[str]) -> ReportRow:
        return self.runner.row(rid, "vault", name, [*self.cli, *argv])

    def setup_rows(self) -> list[ReportRow]:
        steps: list[tuple[str, list[str]]] = [
            ("vault.setup", ["setup", "--root", str(self.proj)]),
            ("vault.validate", ["validate"]),
            ("vault.ingest_list", ["ingest", "--list"]),
            ("vault.integrations_status", ["integrations", "status"]),
            ("vault.wake_up", ["wake-up"]),
            ("vault.list_topics", ["list-topics"]),
        ]
        return [self._row(rid, "llm-wiki " + " ".join(argv), argv) for rid, argv in steps]

    def ingest_rows(self) -> list[ReportRow]:
        self.sample.write_text("# Report note\n\nBody.\n", encoding="utf-8")
        ingest = self._row(
            "vault.ingest_file",
            "ingest file … --out report-note.md",
            ["ingest", "file", str(self.sample), "--out", "report-note.md"],
        )
        if not ingest.ok:
            return [ingest]
        validate = self._row(
            "vault.raw_validate",
            "raw validate report-note.md",
            ["raw", "validate", "report-note.md"],
        )
        return [ingest, validate]

    def build_rows(self) -> list[ReportRow]:
        (self.vault / "wiki" / "report.md").write_text("# R\n\n[[index]]\n", encoding="utf-8")
        gout = self.scratch / "graph-out"
        return [
            self._row("vault.build_site", "build-site", ["build-site"]),
            self._row(
                "vault.validate_wikilinks", "validate --wikilinks", ["validate", "--wikilinks"]
            ),
            self._row("vault.graph", "graph --out <tmp>", ["graph", "--out", str(gout)]),
            self._row("vault.git_status", "git status", ["git", "status"]),
            self._row(
                "vault.research_loop_dry",
                "research-loop --dry-run",
                ["research-loop", "--dry-run"],
            ),
        ]

    def _command_doc_row(self, fname: str, line: str, *, network: bool) -> ReportRow:
        raw = line[len("llm-wiki ") :].strip() if line.startswith("llm-wiki ") else line
        try:
            argv = shlex.split(raw)
        except ValueError as e:
            return ReportRow(f"cmd.{fname}.parse", "command_doc", line[:80], False, 0, str(e))
        action, reason = _classify_argv(argv, network=network)
        rid = f"cmd.{fname}:{line[:48]}"
        if action in ("skip", "network"):
            return ReportRow(rid, "command_doc", line[:100], True, 0, reason, skipped=True)
        run_argv = list(argv)
        if action == "rewrite_file":
            run_argv = ["ingest", "file", str(self.sample), "--out", "harvest-copy.md"]
        return self.runner.row(rid, "command_doc", line[:100], [*self.cli, *run_argv])

    def command_doc_rows(self, commands_dir: Path, *, network: bool) -> list[ReportRow]:
        return [
            self._command_doc_row(fname, line, network=network)
            for fname, line in harvest_llm_wiki_lines(commands_dir)
        ]

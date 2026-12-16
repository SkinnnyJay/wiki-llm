"""Summarize report rows and print them as markdown, plain text or JSON."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

from lib.choices import FAIL_LABEL
from lib.fields import FAILED, SKIPPED
from lib.test_report_rows import ReportRow
from lib.text_formats import UTF8


def summarize(rows: list[ReportRow]) -> dict[str, int]:
    failed = sum(1 for r in rows if not r.ok and not r.skipped)
    skipped = sum(1 for r in rows if r.skipped)
    passed = sum(1 for r in rows if r.ok and not r.skipped)
    return {
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "total": len(rows),
    }


def print_markdown(rows: list[ReportRow], summary: dict[str, int]) -> None:
    print("# llm-wiki test report\n")
    print("| Result | ID | Category | Name | ms | Detail |")
    print("|--------|-----|----------|------|-----|--------|")
    for r in rows:
        mark = "SKIP" if r.skipped else ("PASS" if r.ok else FAIL_LABEL)
        name = (r.name or r.id)[:60].replace("|", "\\|")
        det = (r.detail or "")[:80].replace("|", "\\|")
        print(f"| {mark} | `{r.id}` | {r.category} | {name} | {r.ms:.1f} | {det} |")
    print()
    print(
        f"**Summary:** {summary['passed']} passed, {summary[FAILED]} failed, "
        f"{summary[SKIPPED]} skipped, {len(rows)} rows."
    )


def print_plain(rows: list[ReportRow], summary: dict[str, int]) -> None:
    w = max(len(r.id) for r in rows) if rows else 10
    for r in rows:
        st = "SKIP" if r.skipped else ("ok" if r.ok else "NO")
        print(f"{st:4} {r.category:12} {r.id:{w}} {r.ms:8.1f}ms  {r.detail}")
    print(f"\n{summary['passed']} passed, {summary[FAILED]} failed, {summary[SKIPPED]} skipped")


def write_json(json_out: Path, rows: list[ReportRow], summary: dict[str, int]) -> None:
    payload = {"summary": summary, "rows": [asdict(r) for r in rows]}
    json_out.write_text(json.dumps(payload, indent=2), encoding=UTF8)
    print(f"\nWrote JSON → {json_out}", file=sys.stderr)

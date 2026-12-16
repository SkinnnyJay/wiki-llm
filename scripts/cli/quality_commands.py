"""Knowledge gates: validate, lint, diff, compile and knowledge-test."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from lib import fields, layout
from lib.config_loader import load_config
from lib.paths import resolve_vault
from lib.sitegen import collect_wiki

from cli import defaults, keys
from cli.arguments import CompileArgs, DiffArgs, KnowledgeTestArgs, LintArgs, ValidateArgs

MISSING_TAGS_SHOWN = 15


def _missing_layout(vault: Path) -> list[str]:
    errs: list[str] = []
    for p in [
        vault / defaults.CONFIG_FILE,
        vault / defaults.WIKI_DIR / layout.INDEX_FILE,
        vault / layout.CLAUDE_MD,
    ]:
        if not p.is_file():
            errs.append(
                f"missing {p.relative_to(vault) if vault in p.parents or p == vault else p}"
            )
    return errs


def _broken_wikilinks(vault: Path, cfg: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    graph = collect_wiki(vault, cfg)
    ids = {n["id"] for n in graph.get(fields.NODES, [])}
    seen: set[tuple[str, str, str]] = set()
    for e in graph.get(fields.EDGES, []):
        tgt = e.get("target")
        src = e.get(keys.SOURCE)
        if tgt not in ids:
            key = (str(src), str(tgt), str(e.get("kind", "")))
            if key not in seen:
                errs.append(f"broken wikilink from {src} → {tgt}")
                seen.add(key)
    return errs


def _schema_errors(vault: Path, cfg: dict[str, Any]) -> list[str]:
    from lib.wiki_schema import SCHEMA_EXEMPT_NAMES, validate_page_schema

    errs: list[str] = []
    wiki = vault / defaults.WIKI_DIR
    compile_cfg = cfg.get(keys.COMPILE) or {}
    require_sources = bool(compile_cfg.get("require_sources", True))
    require_updated = bool(compile_cfg.get("require_updated", False))
    if not wiki.is_dir():
        return errs
    for path in wiki.rglob(layout.MARKDOWN_GLOB):
        if ".og" in path.parts or path.name in SCHEMA_EXEMPT_NAMES:
            continue
        text = path.read_text(encoding=defaults.ENCODING, errors=defaults.DECODE_ERRORS)
        for msg in validate_page_schema(
            path,
            text,
            require_sources=require_sources,
            require_updated=require_updated,
        ):
            rel = path.relative_to(wiki).as_posix()
            errs.append(f"schema {rel}: {msg}")
    return errs


def cmd_validate(args: argparse.Namespace) -> int:
    options = ValidateArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    errs = _missing_layout(vault)
    try:
        cfg = load_config(vault)
    except json.JSONDecodeError as e:
        print(f"Invalid {defaults.CONFIG_FILE}: {e}", file=sys.stderr)
        return 1
    try:
        json.dumps(cfg)
    except Exception as e:
        errs.append(f"config not JSON-serializable: {e}")
    if options.wikilinks:
        errs.extend(_broken_wikilinks(vault, cfg))
    if options.schema or (cfg.get(keys.COMPILE) or {}).get("schema_required"):
        errs.extend(_schema_errors(vault, cfg))
    if errs:
        print("Validation issues:", *errs, sep="\n  - ", file=sys.stderr)
        return 1
    print("OK")
    return 0


def _print_lint_report(report: dict[str, Any]) -> None:
    counts = report.get(fields.COUNTS) or {}
    print(f"lint: {counts.get(keys.ISSUES, 0)} issue(s)  ok={report.get('ok')}")
    for it in report.get(keys.ISSUES) or []:
        print(f"  [{it.get(fields.CODE)}] {it.get(keys.PATH)}: {it.get(keys.MESSAGE)}")
    missing = report.get("coverage_missing_tags") or []
    if missing:
        print(f"  coverage: {len(missing)} tag(s) without matching wiki page stem")
        for t in missing[:MISSING_TAGS_SHOWN]:
            print(f"    - {t}")
    if report.get(keys.REPORT_PATH):
        print(f"  wrote {report[keys.REPORT_PATH]}")


def cmd_lint(args: argparse.Namespace) -> int:
    from lib.emit import emit_json
    from lib.wiki_lint import lint_vault, write_lint_report

    options = LintArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    report = lint_vault(
        vault,
        cfg,
        check_schema=True if options.schema else None,
        check_stale=not options.no_stale,
        check_outputs=not options.no_outputs,
    )
    if options.write_report:
        path = write_lint_report(vault, report)
        report[keys.REPORT_PATH] = str(path)
    if options.json_out:
        emit_json(report)
    else:
        _print_lint_report(report)
    return 0 if report.get("ok") else 1


def cmd_diff(args: argparse.Namespace) -> int:
    from lib.emit import emit_json
    from lib.wiki_diff import format_diff_text, knowledge_diff, write_diff_json

    options = DiffArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    since = options.since or defaults.DEFAULT_DIFF_REF
    report = knowledge_diff(vault, cfg, since=since)
    if options.write_report:
        path = write_diff_json(vault, report)
        report[keys.REPORT_PATH] = str(path)
    if options.json_out:
        emit_json(report)
    else:
        sys.stdout.write(format_diff_text(report))
        if report.get(keys.REPORT_PATH):
            print(f"wrote {report[keys.REPORT_PATH]}")
    return 0 if report.get("ok") else 1


def cmd_compile(args: argparse.Namespace) -> int:
    """Run knowledge CI gates after agent/wiki merge (lint + validate + optional KG)."""
    from lib.compile_pipeline import run_compile

    options = CompileArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    raw = (options.raw or "").strip() or None
    result = run_compile(
        vault,
        cfg,
        skip_kg=options.no_kg,
        skip_site=options.no_site,
        strict_schema=options.schema,
        json_out=options.json_out,
        raw_path=raw,
        write_stubs=options.stubs,
    )
    return int(result.get("exit_code", 1))


def _find_tests_file(vault: Path, requested: str | None) -> Path:
    from lib.paths import plugin_root

    path = Path(requested or "")
    if path.is_file():
        return path
    for c in [
        vault / defaults.KNOWLEDGE_TESTS_NAME,
        vault / layout.OUTPUTS_DIR / defaults.KNOWLEDGE_TESTS_NAME,
        plugin_root() / "examples" / defaults.KNOWLEDGE_TESTS_NAME,
    ]:
        if c.is_file():
            return c
    return path


def cmd_knowledge_test(args: argparse.Namespace) -> int:
    """Run knowledge regression tests (claim contains/absent) against wiki/."""
    from lib.emit import emit_json
    from lib.knowledge_tests import load_knowledge_tests, run_knowledge_tests

    options = KnowledgeTestArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    path = _find_tests_file(vault, options.file)
    if not path.is_file():
        print(
            "knowledge-test: provide --file PATH (JSON list of {id,path,contains})",
            file=sys.stderr,
        )
        return 1
    tests = load_knowledge_tests(path)
    report = run_knowledge_tests(vault, tests)
    report[keys.FILE] = str(path)
    if options.json_out:
        emit_json(report)
    else:
        print(f"knowledge-test: {report['total'] - report['failed']}/{report['total']} passed")
        for r in report.get("results") or []:
            mark = "ok" if r.get("ok") else "FAIL"
            detail = f" — {r.get('detail')}" if r.get("detail") else ""
            print(f"  [{mark}] {r.get('id')}{detail}")
    return 0 if report.get("ok") else 1

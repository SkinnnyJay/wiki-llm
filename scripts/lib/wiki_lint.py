"""Deterministic wiki lint for knowledge CI (orphans, links, schema, freshness)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from lib.config_keys import COMPILE, REQUIRE_SOURCES, SCHEMA_REQUIRED
from lib.fields import CODE
from lib.layout import OUTPUTS_DIR
from lib.wiki_lint_checks import (
    PageRules,
    broken_link_issues,
    claim_issues,
    missing_tag_pages,
    outputs_overlap_issues,
    page_issues,
)


@dataclass(frozen=True)
class LintOptions:
    """Keyword options accepted by ``lint_vault``."""

    check_schema: bool | None = None
    check_stale: bool = True
    check_outputs: bool = True
    only_pages: list[str] | None = None


def _page_rules(compile_cfg: dict[str, Any], options: LintOptions) -> PageRules:
    check_schema = options.check_schema
    if check_schema is None:
        check_schema = bool(compile_cfg.get(SCHEMA_REQUIRED, False))
    only_pages = options.only_pages
    return PageRules(
        check_schema=check_schema,
        require_sources=bool(compile_cfg.get(REQUIRE_SOURCES, check_schema)),
        require_updated=bool(compile_cfg.get("require_updated", False)),
        check_stale=options.check_stale,
        page_allow=(None if only_pages is None else {p.replace("\\", "/") for p in only_pages}),
    )


def lint_vault(vault: Path, cfg: dict[str, Any], **options: Any) -> dict[str, Any]:
    """
    Run deterministic wiki health checks. ``options`` are the ``LintOptions`` fields.

    Returns a JSON-serializable report with ok, issues[], counts.
    When ``only_pages`` is set (wiki-relative paths), restrict orphan/schema/stale
    checks to those pages (broken link scan stays vault-wide).
    """
    opts = LintOptions(**options)
    compile_cfg = cfg.get(COMPILE) or {}
    rules = _page_rules(compile_cfg, opts)
    full_vault = rules.page_allow is None

    issues = broken_link_issues(vault, cfg)
    issues.extend(page_issues(vault, rules))
    if opts.check_outputs and full_vault:
        issues.extend(outputs_overlap_issues(vault))
    issues.extend(claim_issues(vault, compile_cfg, opts.only_pages))
    coverage_missing = missing_tag_pages(vault) if full_vault else []

    by_code: dict[str, int] = {}
    for it in issues:
        by_code[it[CODE]] = by_code.get(it[CODE], 0) + 1

    only_pages = opts.only_pages
    return {
        "ok": len(issues) == 0,
        "generated": date.today().isoformat(),
        "vault": str(vault),
        "counts": {"issues": len(issues), "by_code": by_code},
        "coverage_missing_tags": coverage_missing[:50],
        "issues": issues,
        "only_pages": list(only_pages) if only_pages is not None else None,
    }


def write_lint_report(vault: Path, report: dict[str, Any]) -> Path:
    out_dir = vault / OUTPUTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "lint-report.json"
    from lib.json_index import atomic_write_json

    atomic_write_json(path, report)
    return path

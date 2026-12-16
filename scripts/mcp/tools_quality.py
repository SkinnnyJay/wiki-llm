"""MCP tool handlers that check the vault: validate, test, lint and compile."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ingest.constants import OUTPUTS_DIR, PATH_KEY, WIKI_DIR
from lib import choices, fields, layout
from lib.paths import plugin_root

from mcp.constants import COMPILE_GATE, CONFIG_FILE, KNOWLEDGE_TESTS_FILE, READ_ONLY_MODE
from mcp.ctx import get_cfg, mcp_cfg, no_vault, require_vault, vault_ok
from mcp.registry import tools_mode

_OPTIONAL_RAW_FIELDS = (fields.SKIPPED, "autofix_applied")


def _compile_refusal() -> dict[str, Any] | None:
    if not bool(mcp_cfg().get(COMPILE_GATE, False)):
        return {"skipped": True, "reason": "mcp.compile_enabled is false"}
    return None


def tool_wiki_validate() -> dict[str, Any]:
    """Vault health check — returns list of issues (empty = healthy)."""
    if not vault_ok():
        return no_vault()
    vault = require_vault()
    errs: list[str] = []
    for p in [vault / CONFIG_FILE, vault / WIKI_DIR / layout.INDEX_FILE, vault / layout.CLAUDE_MD]:
        if not p.is_file():
            errs.append(f"missing {p.relative_to(vault)}")
    return {"valid": len(errs) == 0, "issues": errs}


def tool_wiki_knowledge_test(file: str = "") -> dict[str, Any]:
    """Run knowledge regression tests against wiki/ (contains/absent assertions)."""
    if not vault_ok():
        return no_vault()
    vault = require_vault()
    from lib.knowledge_tests import load_knowledge_tests, run_knowledge_tests

    path = Path(file) if file else Path()
    if not path.is_file():
        candidates = [
            vault / KNOWLEDGE_TESTS_FILE,
            vault / OUTPUTS_DIR / KNOWLEDGE_TESTS_FILE,
            plugin_root() / "examples" / KNOWLEDGE_TESTS_FILE,
        ]
        for c in candidates:
            if c.is_file():
                path = c
                break
    if not path.is_file():
        return {
            "ok": False,
            "error": "No knowledge-tests JSON found (pass file= or add vault knowledge-tests.json)",
        }
    tests = load_knowledge_tests(path)
    report = run_knowledge_tests(vault, tests)
    report[choices.FILE] = str(path)
    return report


def tool_wiki_raw_validate(path: str, autofix: bool = False) -> dict[str, Any]:
    """Validate a raw/ file (optional deterministic autofix, same as CLI)."""
    if not vault_ok():
        return no_vault()
    vault = require_vault()
    mode = tools_mode(mcp_cfg())
    if autofix and mode == READ_ONLY_MODE:
        return {
            "error": "autofix is not allowed when mcp.tools_mode is read_only",
            "hint": "Call without autofix, or use tools_mode full",
        }
    from lib.raw_validate import validate_raw_file_result

    r = validate_raw_file_result(vault, get_cfg(), path, autofix=autofix)
    if r[fields.ERROR]:
        return {"error": r[fields.ERROR]}
    out: dict[str, Any] = {
        "valid": r["valid"],
        "path": r[PATH_KEY],
        "issues": r[fields.ISSUES],
    }
    for extra in _OPTIONAL_RAW_FIELDS:
        if r[extra]:
            out[extra] = r[extra]
    return out


def tool_wiki_lint(
    schema: bool = False,
    check_stale: bool = True,
    check_outputs: bool = True,
) -> dict[str, Any]:
    """Deterministic wiki health lint (writes outputs/lint-report.json + claims when enabled)."""
    if not vault_ok():
        return no_vault()
    refusal = _compile_refusal()
    if refusal is not None:
        return refusal
    vault = require_vault()
    from lib.wiki_lint import lint_vault, write_lint_report

    cfg = get_cfg()
    report = lint_vault(
        vault,
        cfg,
        check_schema=True if schema else None,
        check_stale=check_stale,
        check_outputs=check_outputs,
    )
    path = write_lint_report(vault, report)
    return {
        "ok": bool(report.get("ok")),
        "counts": report.get(fields.COUNTS),
        "issues": report.get(fields.ISSUES, [])[:50],
        "report": str(path.relative_to(vault)),
    }


def tool_wiki_compile(
    schema: bool = False,
    no_kg: bool = False,
    no_site: bool = False,
    raw: str = "",
    stubs: bool = False,
) -> dict[str, Any]:
    """Run knowledge CI gates (validate + lint/claims + KG conflicts + optional site)."""
    if not vault_ok():
        return no_vault()
    refusal = _compile_refusal()
    if refusal is not None:
        return refusal
    vault = require_vault()
    from lib.compile_pipeline import run_compile

    allow_site = bool(mcp_cfg().get("compile_allow_site", False))
    skip_site = bool(no_site) or not allow_site
    result = run_compile(
        vault,
        get_cfg(),
        skip_kg=bool(no_kg),
        skip_site=skip_site,
        strict_schema=bool(schema),
        json_out=False,
        raw_path=(raw or "").strip() or None,
        write_stubs=bool(stubs),
    )
    if not allow_site and not no_site:
        result = {
            **result,
            "site_note": "viewer rebuild skipped unless mcp.compile_allow_site=true",
        }
    return result

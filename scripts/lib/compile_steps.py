"""The individual gates of the compile pipeline, each producing one step record."""

from __future__ import annotations

from pathlib import Path
from typing import Any

Step = dict[str, Any]


def validate_step(vault: Path) -> Step:
    required = [vault / "config.json", vault / "wiki" / "index.md", vault / "CLAUDE.md"]
    missing = [str(p) for p in required if not p.is_file()]
    if missing:
        return {"step": "validate", "ok": False, "missing": missing}
    return {"step": "validate", "ok": True}


def scope_step(vault: Path, raw_path: str) -> tuple[Step, list[str] | None]:
    """Limit later gates to pages citing ``raw_path``; pages are None if it is invalid."""
    from lib.claims import normalize_raw_rel, pages_citing_raw

    try:
        needle = normalize_raw_rel(raw_path)
    except ValueError as exc:
        return {"step": "scope", "ok": False, "error": str(exc)}, None
    only_pages = pages_citing_raw(vault, needle)
    step = {
        "step": "scope",
        "ok": True,
        "raw": needle,
        "pages": only_pages,
        "page_count": len(only_pages),
    }
    return step, only_pages


def lint_step(
    vault: Path,
    cfg: dict[str, Any],
    *,
    strict_schema: bool,
    only_pages: list[str] | None,
) -> Step:
    from lib.wiki_lint import lint_vault, write_lint_report

    lint_report = lint_vault(
        vault,
        cfg,
        check_schema=True if strict_schema else None,
        only_pages=only_pages,
    )
    report_path = write_lint_report(vault, lint_report)
    return {
        "step": "lint",
        "ok": bool(lint_report.get("ok")),
        "issues": lint_report.get("counts", {}).get("issues", 0),
        "report": str(report_path),
        "only_pages": only_pages,
    }


def claims_step(vault: Path) -> Step | None:
    claims_path = vault / "outputs" / "claims.json"
    if not claims_path.is_file():
        return None
    return {"step": "claims", "ok": True, "path": str(claims_path)}


def stubs_step(vault: Path, only_pages: list[str] | None) -> Step:
    from lib.claims import extract_vault_claims, write_claim_stubs

    stub_claims = extract_vault_claims(vault, only_pages=only_pages)
    stub_result = write_claim_stubs(vault, stub_claims, only_pages=only_pages)
    return {
        "step": "stubs",
        "ok": True,
        "count": stub_result.get("count", 0),
        "paths": stub_result.get("paths", []),
    }


def kg_step(vault: Path, cfg: dict[str, Any], compile_cfg: dict[str, Any], *, skip: bool) -> Step:
    """Rebuild the graph and fail on predicate conflicts unless configured otherwise."""
    if skip or not (cfg.get("knowledge_graph") or {}).get("enabled", True):
        return {"step": "kg", "ok": True, "skipped": True}
    from lib.fact_checker import find_predicate_conflicts
    from lib.knowledge_graph import get_kg_backend, rebuild_knowledge_graph

    kg = get_kg_backend(vault, cfg)
    rebuild = rebuild_knowledge_graph(vault, cfg, backend=kg)
    kg = get_kg_backend(vault, cfg)
    conflicts = find_predicate_conflicts(list(kg.all_triples()))
    return {
        "step": "kg",
        "ok": len(conflicts) == 0,
        "skipped": False,
        "rebuild": rebuild,
        "conflicts": len(conflicts),
        "conflict_rows": [
            {
                "subject": c["subject"],
                "predicate": c["predicate"],
                "objects": c["objects"],
            }
            for c in conflicts[:20]
        ],
    }


def kg_step_fails(step: Step, compile_cfg: dict[str, Any]) -> bool:
    return bool(step.get("conflicts")) and bool(compile_cfg.get("fail_on_kg_conflicts", True))


def site_step(vault: Path, cfg: dict[str, Any], *, skip: bool) -> Step:
    if skip or not (cfg.get("viewer") or {}).get("enabled", True):
        return {"step": "site", "ok": True, "skipped": True}
    from lib.sitegen import build_site, site_is_stale

    if not site_is_stale(vault):
        return {
            "step": "site",
            "ok": True,
            "skipped": False,
            "built": False,
            "reason": "up-to-date",
        }
    out = build_site(vault, cfg)
    return {"step": "site", "ok": True, "skipped": False, "built": True, "output": str(out)}

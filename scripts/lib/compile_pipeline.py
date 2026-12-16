"""Compile pipeline: knowledge CI gates after wiki merge."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.choices import CLAIMS, FAIL_LABEL, LINT, SITE, STUBS
from lib.compile_steps import (
    Step,
    claims_step,
    kg_step,
    kg_step_fails,
    lint_step,
    scope_step,
    site_step,
    stubs_step,
    validate_step,
)
from lib.config_keys import COMPILE, REQUIRE_SOURCES, SCHEMA_REQUIRED
from lib.fields import CONFLICTS, COUNT, ERROR, ISSUES, PATH, SCOPE, SKIPPED, STEP


@dataclass(frozen=True)
class CompileOptions:
    """Keyword options accepted by ``run_compile``."""

    skip_kg: bool = False
    skip_site: bool = False
    strict_schema: bool = False
    json_out: bool = False
    raw_path: str | None = None
    write_stubs: bool = False


def _strict_config(cfg: dict[str, Any]) -> dict[str, Any]:
    compile_cfg = dict(cfg.get(COMPILE) or {})
    compile_cfg[SCHEMA_REQUIRED] = True
    compile_cfg[REQUIRE_SOURCES] = True
    return {**cfg, "compile": compile_cfg}


def _invalid_scope(vault: Path, steps: list[Step], *, json_out: bool) -> dict[str, Any]:
    from lib.emit import emit_json

    result = {
        "ok": False,
        "exit_code": 1,
        "vault": str(vault),
        "steps": steps,
        "hint": "Invalid --raw path; use a vault-relative raw/… path without '..'.",
    }
    if json_out:
        emit_json(result)
    else:
        print("compile: FAIL")
        print(f"  [fail] scope {steps[-1][ERROR]}", file=sys.stderr)
    return result


def _step_detail(s: Step) -> str:
    name = s.get(STEP)
    ran = not s.get(SKIPPED)
    detail = ""
    if name == SCOPE:
        detail = f" raw={s.get('raw')} pages={s.get('page_count')}"
    elif name == LINT:
        detail = f" issues={s.get(ISSUES)} report={s.get('report')}"
    elif name == CLAIMS:
        detail = f" path={s.get(PATH)}"
    elif name == STUBS:
        detail = f" count={s.get(COUNT)}"
    elif name == "kg" and ran:
        detail = f" conflicts={s.get(CONFLICTS)}"
    elif name == SITE and ran:
        detail = f" built={s.get('built')}"
    return detail


def _emit_result(result: dict[str, Any], *, json_out: bool) -> None:
    from lib.emit import emit_json

    if json_out:
        emit_json(result)
        return
    exit_code = result["exit_code"]
    status = "OK" if exit_code == 0 else FAIL_LABEL
    print(f"compile: {status}")
    for s in result["steps"]:
        print(f"  [{'ok' if s.get('ok') else 'fail'}] {s.get(STEP)}{_step_detail(s)}")
    if exit_code != 0:
        print(result["hint"], file=sys.stderr)


def _gate_steps(
    vault: Path,
    cfg: dict[str, Any],
    options: CompileOptions,
    only_pages: list[str] | None,
) -> tuple[list[Step], bool]:
    """Run the gates after scoping; return their records and whether any gate failed."""
    compile_cfg = dict(cfg.get(COMPILE) or {})
    lint = lint_step(vault, cfg, strict_schema=options.strict_schema, only_pages=only_pages)
    steps = [lint]
    claims = claims_step(vault)
    if claims is not None:
        steps.append(claims)
    if bool(options.write_stubs) or bool(compile_cfg.get("auto_stubs", False)):
        steps.append(stubs_step(vault, only_pages))
    kg = kg_step(vault, cfg, compile_cfg, skip=options.skip_kg)
    steps.append(kg)
    steps.append(site_step(vault, cfg, skip=options.skip_site))
    return steps, not lint["ok"] or kg_step_fails(kg, compile_cfg)


def run_compile(vault: Path, cfg: dict[str, Any], **options: Any) -> dict[str, Any]:
    """
    Gates only — does not auto-write topic pages under ``wiki/``
    (agent still merges raw→wiki). Optional ``write_stubs`` writes drafts under
    ``outputs/stubs/`` only. ``options`` are the ``CompileOptions`` fields.
    """
    opts = CompileOptions(**options)
    steps: list[Step] = [validate_step(vault)]
    failed = not steps[0]["ok"]
    only_pages: list[str] | None = None

    if opts.strict_schema:
        cfg = _strict_config(cfg)

    if opts.raw_path:
        step, only_pages = scope_step(vault, opts.raw_path)
        steps.append(step)
        if not step["ok"]:
            return _invalid_scope(vault, steps, json_out=opts.json_out)

    gate_steps, gates_failed = _gate_steps(vault, cfg, opts, only_pages)
    steps.extend(gate_steps)
    exit_code = 1 if failed or gates_failed else 0
    result: dict[str, Any] = {
        "ok": exit_code == 0,
        "exit_code": exit_code,
        "vault": str(vault),
        "steps": steps,
        "hint": (
            "Compile gates check the wiki; topic pages are still written by "
            "/llm-wiki:ingest / wiki-ingest (or manual edits). "
            "Optional --stubs writes drafts under outputs/stubs/ only."
        ),
    }
    _emit_result(result, json_out=opts.json_out)
    return result

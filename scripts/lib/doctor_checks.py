"""The individual diagnostics behind ``doctor``; each appends to a ``Findings``."""

from __future__ import annotations

import importlib.util
import json
import sqlite3
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lib.config_loader import DEFAULTS, merge_missing_defaults, save_config
from lib.paths import plugin_root
from lib.search import FALLBACK_BACKEND, VALID_BACKENDS

_SECRET_PARTS = ("secret", "token", "password", "api_key", "key_env")


def _check(name: str, status: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"name": name, "status": status, "message": message, **extra}


@dataclass
class Findings:
    checks: list[dict[str, Any]] = field(default_factory=list)
    fixes: list[str] = field(default_factory=list)

    def add(self, name: str, status: str, message: str, **extra: Any) -> None:
        self.checks.append(_check(name, status, message, **extra))


def _safe_default_repairs(data: dict[str, Any]) -> list[str]:
    """Replace only blank scalar config values that have non-blank defaults."""
    repaired: list[str] = []

    def visit(current: dict[str, Any], defaults: dict[str, Any], prefix: str = "") -> None:
        for key, default in defaults.items():
            path = f"{prefix}.{key}" if prefix else key
            value = current.get(key)
            if isinstance(default, dict) and isinstance(value, dict):
                visit(value, default, path)
                continue
            if (
                key in current
                and value in (None, "")
                and default not in (None, "")
                and not any(part in path.lower() for part in _SECRET_PARTS)
            ):
                current[key] = deepcopy(default)
                repaired.append(path)

    visit(data, DEFAULTS)
    return repaired


def _fts5_available() -> bool:
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE VIRTUAL TABLE pages USING fts5(content)")
        return True
    except sqlite3.OperationalError:
        return False
    finally:
        conn.close()


def check_vault(found: Findings, vault: Path, *, fix: bool) -> None:
    if vault.is_dir():
        found.add("vault", "ok", str(vault))
        return
    if fix:
        vault.mkdir(parents=True, exist_ok=True)
        found.fixes.append("created vault directory")
    found.add(
        "vault",
        "ok" if vault.is_dir() else "error",
        str(vault) if vault.is_dir() else f"missing: {vault}",
    )


def _repair_config(found: Findings, vault: Path, config: dict[str, Any]) -> None:
    added = merge_missing_defaults(config)
    configured_version = config.get("version")
    default_version = DEFAULTS["version"]
    version_changed = configured_version != default_version
    if version_changed:
        config["version"] = default_version
        found.fixes.append(
            f"updated config version from {configured_version!r} to {default_version!r}"
        )
    repaired = _safe_default_repairs(config)
    if added or repaired or version_changed:
        save_config(vault, config)
        found.fixes.extend(f"added missing default for {path}" for path in added)
        found.fixes.extend(f"restored default for {path}" for path in repaired)


def check_config(found: Findings, vault: Path, *, fix: bool) -> dict[str, Any] | None:
    """Parse config.json, repairing it when asked; None if missing or unparseable."""
    config_path = vault / "config.json"
    if not config_path.is_file():
        found.add("config", "error", "config.json is missing; run: llm-wiki setup")
        return None
    config: dict[str, Any] | None = None
    try:
        parsed = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("JSON root must be an object")
        config = parsed
        if fix:
            _repair_config(found, vault, config)
        found.add("config", "ok", str(config_path))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        found.add("config", "error", f"invalid config.json: {exc}")
    return config


def check_directories(found: Findings, vault: Path, *, fix: bool) -> None:
    for name in ("raw", "wiki"):
        path = vault / name
        if not path.is_dir() and fix:
            path.mkdir(parents=True, exist_ok=True)
            found.fixes.append(f"created {name}/")
        found.add(
            f"directory.{name}",
            "ok" if path.is_dir() else "error",
            str(path) if path.is_dir() else f"missing: {path}",
        )


def _check_search_backend(found: Findings, backend: Any) -> None:
    name = "search_backend"
    if backend not in VALID_BACKENDS:
        found.add(name, "error", f"unsupported backend: {backend!r}")
    elif backend in FALLBACK_BACKEND and importlib.util.find_spec("chromadb") is None:
        fallback = FALLBACK_BACKEND[backend]
        found.add(
            name,
            "warn",
            f"{backend} unavailable (chromadb not installed); falls back to {fallback}",
            configured=backend,
            active=fallback,
        )
    elif backend in {"fts5", "hybrid"} and not _fts5_available():
        found.add(name, "error", "SQLite was built without FTS5 support")
    else:
        found.add(name, "ok", f"{backend} available", configured=backend)


def check_mcp(found: Findings, config: dict[str, Any] | None) -> None:
    if config is None:
        found.add("mcp.enabled", "warn", "not checked because config is invalid")
        found.add("search_backend", "warn", "not checked because config is invalid")
        return
    mcp = config.get("mcp")
    mcp = mcp if isinstance(mcp, dict) else {}
    enabled = mcp.get("enabled", DEFAULTS["mcp"]["enabled"])
    found.add("mcp.enabled", "ok" if enabled else "warn", f"enabled={bool(enabled)}")
    _check_search_backend(found, mcp.get("search_backend", DEFAULTS["mcp"]["search_backend"]))


def check_environment(found: Findings, vault: Path) -> None:
    """Quarantined index files and the optional hook scripts."""
    quarantined = (
        sorted(
            str(path.relative_to(vault)) for path in vault.rglob("*.corrupt.*") if path.is_file()
        )
        if vault.is_dir()
        else []
    )
    found.add(
        "corrupt_indexes",
        "warn" if quarantined else "ok",
        f"{len(quarantined)} quarantined index file(s)" if quarantined else "none",
        files=quarantined,
    )
    hooks_dir = plugin_root() / "hooks"
    found.add(
        "hooks",
        "ok" if hooks_dir.is_dir() else "warn",
        f"Optional hook scripts: {hooks_dir}; see hooks/README.md",
    )


def _check_lint(found: Findings, vault: Path, config: dict[str, Any]) -> None:
    try:
        from lib.wiki_lint import lint_vault

        lint_cfg = {
            **config,
            "compile": {
                **(config.get("compile") or {}),
                "extract_claims": False,
                "fail_on_uncited_claims": False,
            },
        }
        lint_report = lint_vault(
            vault,
            lint_cfg,
            check_schema=False,
            check_stale=False,
            check_outputs=False,
        )
        n_issues = int((lint_report.get("counts") or {}).get("issues") or 0)
        found.add(
            "lint",
            "warn" if n_issues else "ok",
            f"{n_issues} issue(s)" if n_issues else "clean",
            issues=n_issues,
        )
    except Exception as exc:
        found.add("lint", "warn", f"lint failed: {exc}")


def _check_claims(found: Findings, vault: Path) -> None:
    claims_path = vault / "outputs" / "claims.json"
    if not claims_path.is_file():
        found.add("claims", "ok", "no outputs/claims.json yet (run: llm-wiki lint or compile)")
        return
    try:
        payload = json.loads(claims_path.read_text(encoding="utf-8"))
        n_claims = int(payload.get("count") or len(payload.get("claims") or []))
        n_uncited = int(payload.get("uncited") or 0)
        found.add(
            "claims",
            "warn" if n_uncited else "ok",
            f"{n_claims} claim(s), {n_uncited} uncited",
        )
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        found.add("claims", "warn", f"unreadable claims.json: {exc}")


def _check_kg_conflicts(found: Findings, vault: Path, config: dict[str, Any]) -> None:
    kg_cfg = config.get("knowledge_graph") or {}
    if not bool(kg_cfg.get("enabled", True)):
        found.add("kg.conflicts", "ok", "knowledge graph disabled")
        return
    try:
        from lib.fact_checker import find_predicate_conflicts
        from lib.knowledge_graph import get_kg_backend

        kg = get_kg_backend(vault, config)
        conflicts = find_predicate_conflicts(list(kg.all_triples()))
        found.add(
            "kg.conflicts",
            "warn" if conflicts else "ok",
            f"{len(conflicts)} conflict(s)" if conflicts else "none",
            count=len(conflicts),
        )
    except Exception as exc:
        found.add("kg.conflicts", "warn", f"unavailable: {exc}")


def check_content(found: Findings, vault: Path, config: dict[str, Any]) -> None:
    """Compile settings, lint, claims and graph conflicts for a vault with a wiki."""
    compile_cfg = config.get("compile") or {}
    found.add(
        "compile.config",
        "ok",
        (
            f"schema_required={bool(compile_cfg.get('schema_required'))} "
            f"extract_claims={bool(compile_cfg.get('extract_claims', True))} "
            f"fail_on_kg_conflicts={bool(compile_cfg.get('fail_on_kg_conflicts', True))}"
        ),
    )
    _check_lint(found, vault, config)
    _check_claims(found, vault)
    _check_kg_conflicts(found, vault, config)

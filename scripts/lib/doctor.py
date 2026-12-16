"""Non-destructive vault diagnostics and narrowly scoped safe repairs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lib.doctor_checks import (
    Findings,
    check_config,
    check_content,
    check_directories,
    check_environment,
    check_mcp,
    check_vault,
)


def doctor_report(vault: Path, *, fix: bool = False) -> dict[str, Any]:
    """Return a JSON-serializable health report; ``fix`` makes safe repairs only."""
    found = Findings()
    vault = vault.resolve()

    check_vault(found, vault, fix=fix)
    config = check_config(found, vault, fix=fix)
    check_directories(found, vault, fix=fix)
    check_mcp(found, config)
    check_environment(found, vault)
    if config is not None and (vault / "wiki").is_dir():
        check_content(found, vault, config)

    errors = sum(check["status"] == "error" for check in found.checks)
    warnings = sum(check["status"] == "warn" for check in found.checks)
    return {
        "vault_path": str(vault),
        "ok": errors == 0,
        "errors": errors,
        "warnings": warnings,
        "checks": found.checks,
        "fixes": found.fixes,
    }

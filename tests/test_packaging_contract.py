"""Everything importable by packaged code must itself be packaged.

`scripts/sync_agent_docs.py` was imported unguarded by two packaged modules but
appeared in neither `py-modules` nor any `packages.find` include glob, so
`llm-wiki sync-agent-docs` and `llm-wiki check --plugin-repo` raised
ModuleNotFoundError from an installed wheel while working fine from a checkout.
"""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"


def _pyproject() -> dict:
    return tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))


def _packaged_top_level_modules() -> set[str]:
    return set(_pyproject()["tool"]["setuptools"]["py-modules"])


def _packaged_package_prefixes() -> set[str]:
    globs = _pyproject()["tool"]["setuptools"]["packages"]["find"]["include"]
    return {g.rstrip("*") for g in globs}


def _top_level_script_modules() -> set[str]:
    """Modules that exist at scripts/*.py (importable only via sys.path insert)."""
    return {p.stem for p in SCRIPTS.glob("*.py") if p.stem != "__init__"}


def _packaged_source_files() -> list[Path]:
    prefixes = _packaged_package_prefixes()
    out: list[Path] = []
    for pkg in prefixes:
        out.extend(sorted((SCRIPTS / pkg).rglob("*.py")))
    return out


def _imported_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_packaged_code_never_imports_an_unpackaged_top_level_module() -> None:
    shipped = _packaged_top_level_modules()
    unpackaged = _top_level_script_modules() - shipped
    offenders: list[str] = []
    for src in _packaged_source_files():
        for name in _imported_names(src) & unpackaged:
            offenders.append(f"{src.relative_to(REPO)} imports unpackaged '{name}'")
    assert not offenders, "\n".join(sorted(offenders))


def test_declared_py_modules_all_exist() -> None:
    missing = sorted(m for m in _packaged_top_level_modules() if not (SCRIPTS / f"{m}.py").is_file())
    assert not missing, f"py-modules names a nonexistent module: {missing}"

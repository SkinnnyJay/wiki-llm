"""File length, function length and repeated string literal limits for Python source."""

from __future__ import annotations

import ast
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS_DIR))

from script_common import ENCODING, MAIN_MODULE

MAX_FILE_LINES = 300
MAX_FUNCTION_LINES = 60
MIN_LITERAL_LENGTH = 4
MIN_LITERAL_OCCURRENCES = 3
REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES = (SCRIPTS_DIR.name, "benchmarks")


def _sources(package: str) -> Iterator[Path]:
    for path in sorted((REPO_ROOT / package).rglob("*.py")):
        if ".tmp" not in path.parts and "__pycache__" not in path.parts:
            yield path


def _length_violations(path: Path, text: str, tree: ast.Module) -> Iterator[str]:
    name = path.relative_to(REPO_ROOT)
    count = len(text.splitlines())
    if count > MAX_FILE_LINES:
        yield f"{name}: file has {count} lines (max {MAX_FILE_LINES})"
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            length = (node.end_lineno or node.lineno) - node.lineno + 1
            if length > MAX_FUNCTION_LINES:
                yield (
                    f"{name}:{node.lineno}: {node.name} has {length} lines "
                    f"(max {MAX_FUNCTION_LINES})"
                )


def _exempt_nodes(tree: ast.Module) -> set[int]:
    """Ids of constants that are docstrings, dict keys or type annotations."""
    exempt: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr):
            exempt.append(node.value)
        elif isinstance(node, ast.Dict):
            exempt.extend(key for key in node.keys if key is not None)
        elif isinstance(node, ast.arg | ast.AnnAssign) and node.annotation:
            exempt.extend(ast.walk(node.annotation))
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.returns:
            exempt.extend(ast.walk(node.returns))
    return {id(node) for node in exempt}


def _literals(tree: ast.Module) -> Iterator[tuple[str, int]]:
    exempt = _exempt_nodes(tree)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and len(node.value.strip()) >= MIN_LITERAL_LENGTH
            and id(node) not in exempt
        ):
            yield node.value, node.lineno


def _package_violations(package: str) -> Iterator[str]:
    seen: defaultdict[str, list[str]] = defaultdict(list)
    for path in _sources(package):
        text = path.read_text(encoding=ENCODING)
        tree = ast.parse(text, filename=str(path))
        yield from _length_violations(path, text, tree)
        for value, line in _literals(tree):
            seen[value].append(f"{path.relative_to(REPO_ROOT)}:{line}")
    for value, places in seen.items():
        if len(places) >= MIN_LITERAL_OCCURRENCES:
            yield f"{value!r} repeated x{len(places)}: {', '.join(places)}"


def main() -> int:
    violations = [v for package in PACKAGES for v in _package_violations(package)]
    for violation in violations:
        print(violation, file=sys.stderr)
    if violations:
        print(f"{len(violations)} violation(s)", file=sys.stderr)
    return 1 if violations else 0


if __name__ == MAIN_MODULE:
    sys.exit(main())

"""The release version is declared in four files and nothing cross-checked them.

``scripts/lib/version.py`` is canonical; ``pyproject.toml``, ``.claude-plugin/plugin.json``
and ``.cursor-plugin/plugin.json`` restate it. Bumping one and forgetting the others used
to surface as an unrelated CLI test failing on a hardcoded literal. This test names the
real problem instead.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))


def _canonical() -> str:
    from lib.version import __version__

    return __version__


def _pyproject_version() -> str:
    text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'(?m)^version\s*=\s*"([^"]+)"', text)
    assert m, "no version = \"…\" found in pyproject.toml"
    return m.group(1)


def _manifest_version(relpath: str) -> str:
    data = json.loads((REPO / relpath).read_text(encoding="utf-8"))
    return data["version"]


def test_canonical_version_looks_like_a_version() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+([.-]\w+)?", _canonical()), _canonical()


def test_all_version_declarations_agree() -> None:
    canonical = _canonical()
    declared = {
        "pyproject.toml": _pyproject_version(),
        ".claude-plugin/plugin.json": _manifest_version(".claude-plugin/plugin.json"),
        ".cursor-plugin/plugin.json": _manifest_version(".cursor-plugin/plugin.json"),
    }
    mismatched = {k: v for k, v in declared.items() if v != canonical}
    assert not mismatched, (
        f"scripts/lib/version.py says {canonical!r}; these disagree: {mismatched}"
    )

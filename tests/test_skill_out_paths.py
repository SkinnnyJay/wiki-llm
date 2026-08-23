"""``--out`` in the docs must be raw-relative, the way ``raw_destination`` resolves it.

``lib.paths.raw_destination(vault, relative)`` resolves ``vault/raw/<relative>`` and
rejects absolute paths. So a documented ``--out raw/companies/x/profile.md`` silently
lands in ``raw/raw/companies/x/profile.md`` (no error — it is still under ``raw/``),
and a documented ``--out /tmp/foo.json`` hard-fails with SystemExit.

Both classes shipped in ``skills/references/wiki-extract-*.md``. This pins the contract.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SKILLS = REPO / "skills"

_FENCE = re.compile(r"^(```|~~~)")
# --out <token>, quoted or bare, up to the next whitespace / line continuation.
_OUT = re.compile(r"--out(?:=|\s+)(\"[^\"]*\"|'[^']*'|[^\s\\]+)")


def _skill_docs() -> list[Path]:
    return sorted(SKILLS.rglob("*.md"))


def _fenced_out_paths(text: str) -> list[tuple[int, str]]:
    """Only look inside fenced code blocks — prose mentions are not commands."""
    hits: list[tuple[int, str]] = []
    in_fence = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        if _FENCE.match(line.strip()):
            in_fence = not in_fence
            continue
        if not in_fence:
            continue
        for m in _OUT.finditer(line):
            value = m.group(1).strip("\"'")
            if not value or value.startswith("-"):
                continue
            hits.append((lineno, value))
    return hits


def _offence(value: str) -> str | None:
    """Return why this --out value is wrong, or None if it is fine."""
    # Placeholders like [--out research/topic.md] keep their bracket in the token.
    candidate = value.lstrip("[").rstrip("]")
    if candidate.startswith("/") or candidate.startswith("~"):
        return "absolute path (raw_destination raises SystemExit)"
    if candidate.startswith("raw/") or candidate.startswith("${VAULT}"):
        return "raw/-prefixed (raw_destination prepends raw/ again -> raw/raw/...)"
    if "OUT_DIR" in candidate:
        return "uses OUT_DIR, which is the vault-resolved absolute dir; use RAW_REL"
    return None


@pytest.mark.parametrize("path", _skill_docs(), ids=lambda p: str(p.relative_to(REPO)))
def test_documented_out_paths_are_raw_relative(path: Path) -> None:
    text = path.read_text(encoding="utf-8", errors="replace")
    bad = [
        f"{path.relative_to(REPO)}:{lineno} --out {value} -- {why}"
        for lineno, value in _fenced_out_paths(text)
        if (why := _offence(value)) is not None
    ]
    assert not bad, "bad --out path(s):\n" + "\n".join(bad)


def test_extractor_out_sites_are_actually_scanned() -> None:
    """Guard the scanner itself: it must still be finding the --out corpus."""
    total = sum(len(_fenced_out_paths(p.read_text(encoding="utf-8"))) for p in _skill_docs())
    assert total > 40, f"only found {total} --out sites; the fence scanner likely broke"


def test_offence_detects_the_shapes_that_shipped() -> None:
    assert _offence("/tmp/wayback-check.json")
    assert _offence("raw/companies/acme/profile.md")
    assert _offence("${OUT_DIR}/profile.md")
    assert _offence("companies/acme/profile.md") is None
    assert _offence("${RAW_REL}/profile.md") is None

"""Resolve paths that must stay under a vault (or other) root.

This rule was written five times with four different verdict encodings and two
*contradictory* absolute-path policies, selected by which helper a caller happened
to import: `resolve_under` accepted an absolute path that landed under the root,
while `raw_destination` and `raw_file_path` rejected absolute paths outright.
Nothing recorded which policy a given sink wanted.

The one axis on which sinks genuinely differ is now an explicit argument.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path


def resolve_under(
    root: Path,
    relative: str | Path,
    *,
    allow_absolute: bool = True,
) -> Path | None:
    """Resolve ``root / relative`` and ensure the result stays under ``root``.

    Returns the resolved path, or None if it escapes the root. With
    ``allow_absolute=False`` an absolute ``relative`` is rejected even when it
    would land inside the root — the policy the ``raw/`` sinks want.
    """
    root_r = root.resolve()
    rel = Path(relative)
    if rel.is_absolute():
        if not allow_absolute:
            return None
        full = rel.resolve()
    else:
        full = (root_r / rel).resolve()
    try:
        full.relative_to(root_r)
    except ValueError:
        return None
    return full


def resolve_under_any(
    roots: Sequence[Path],
    relative: str | Path,
    *,
    allow_absolute: bool = True,
) -> Path | None:
    """First root that contains ``relative``, or None.

    Two call sites hand-rolled this loop with divergent semantics — one compared
    against an unresolved root, so a symlinked directory produced different
    verdicts for absolute and relative inputs naming the same place.
    """
    for root in roots:
        found = resolve_under(root, relative, allow_absolute=allow_absolute)
        if found is not None:
            return found
    return None

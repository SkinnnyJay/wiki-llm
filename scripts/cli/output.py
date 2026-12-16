"""Progress lines that several commands print in the same words."""

from __future__ import annotations

from pathlib import Path


def report_written(path: Path) -> None:
    print(f"Wrote {path}")


def report_removed(path: Path) -> None:
    print(f"Removed {path}")

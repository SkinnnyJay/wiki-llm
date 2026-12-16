"""Progress lines that several commands print in the same words."""

from __future__ import annotations

from pathlib import Path

from lib import text_formats


def report_written(path: Path) -> None:
    print(f"{text_formats.WROTE_PREFIX}{path}")


def report_removed(path: Path) -> None:
    print(f"Removed {path}")

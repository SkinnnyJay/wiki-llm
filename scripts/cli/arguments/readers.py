"""Typed reads of ``argparse.Namespace`` attributes."""

from __future__ import annotations

import argparse
from pathlib import Path


def _optional_text(args: argparse.Namespace, name: str) -> str | None:
    value = getattr(args, name, None)
    if value is None or isinstance(value, str):
        return value
    raise ValueError(f"{name} must be a string or None")


def _optional_bool(args: argparse.Namespace, name: str) -> bool | None:
    value = getattr(args, name, None)
    if value is None or isinstance(value, bool):
        return value
    raise ValueError(f"{name} must be a boolean or None")


def _required_text(args: argparse.Namespace, name: str) -> str:
    value = getattr(args, name, None)
    if isinstance(value, str) and value.strip():
        return value
    raise ValueError(f"{name} must be a non-empty string")


def _positive_int(args: argparse.Namespace, name: str) -> int:
    value = getattr(args, name, None)
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    raise ValueError(f"{name} must be a positive integer")


def _required_bool(args: argparse.Namespace, name: str) -> bool:
    value = getattr(args, name, None)
    if isinstance(value, bool):
        return value
    raise ValueError(f"{name} must be a boolean")


def _optional_path(args: argparse.Namespace, name: str) -> Path | None:
    value = getattr(args, name, None)
    if value is None or isinstance(value, Path):
        return value
    raise ValueError(f"{name} must be a Path or None")


def _optional_int(args: argparse.Namespace, name: str) -> int | None:
    value = getattr(args, name, None)
    if value is None or (isinstance(value, int) and not isinstance(value, bool)):
        return value
    raise ValueError(f"{name} must be an integer or None")


def _optional_text_list(args: argparse.Namespace, name: str) -> list[str] | None:
    value = getattr(args, name, None)
    if value is None:
        return None
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return value
    raise ValueError(f"{name} must be a list of strings or None")


def required_text(value: str | None, name: str) -> str:
    """Return a non-blank command value after a command-specific decode."""
    if value and value.strip():
        return value
    raise ValueError(f"{name} must be a non-empty string")

"""Argparse ``type=`` converters."""

from __future__ import annotations

import argparse

from lib import text_formats

MAX_PORT = 65535


def positive_int(value: str) -> int:
    """Argparse converter for bounded result limits and similar quantities."""
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def nonnegative_int(value: str) -> int:
    """Argparse converter for quantities where zero has an explicit meaning."""
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a non-negative integer") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return parsed


def port_number(value: str) -> int:
    """Argparse converter for valid TCP/UDP port numbers."""
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a port number from 1 to 65535") from exc
    if not 1 <= parsed <= MAX_PORT:
        raise argparse.ArgumentTypeError("must be a port number from 1 to 65535")
    return parsed


def boolean(value: str) -> bool:
    """Argparse converter that rejects ambiguous boolean spelling."""
    normalized = value.strip().lower()
    if normalized in {text_formats.TRUE_TEXT, "1", "yes", "on"}:
        return True
    if normalized in {text_formats.FALSE_TEXT, "0", "no", "off"}:
        return False
    raise argparse.ArgumentTypeError("must be true or false")

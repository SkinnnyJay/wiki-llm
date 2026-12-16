"""Validation of user-edited search settings before they reach SQLite."""

from __future__ import annotations

import re

from lib.choices import FULL, MEMORY, SQLITE
from lib.config_keys import JOURNAL_MODE, PERFORMANCE, SYNCHRONOUS
from lib.config_loader import DEFAULTS
from lib.text_formats import LOWERCASE_WORD_PATTERN

MAX_ROUTE_LEVEL = 3

_SQLITE_PERF_DEFAULTS = DEFAULTS[PERFORMANCE][SQLITE]

# Allow only known-safe PRAGMA tokens: config may be user-edited.
_ALLOWED_JOURNAL_MODES = frozenset({"wal", "delete", "truncate", "persist", MEMORY, "off"})
_ALLOWED_SYNCHRONOUS_STR = frozenset({"off", "normal", FULL, "extra", "0", "1", "2", "3"})
_INT32_MIN = -(2**31)
_INT32_MAX = 2**31 - 1
DEFAULT_HYBRID_RRF_K = 60
MIN_HYBRID_RRF_K = 1


def _mapping_or_empty(value: object) -> dict[str, object]:
    """Treat malformed user-owned config sections as absent configuration."""
    if not isinstance(value, dict):
        return {}
    return {str(key): item for key, item in value.items()}


def _sanitize_journal_mode(value: object) -> str:
    s = str(value).lower().strip()
    if s in _ALLOWED_JOURNAL_MODES and re.fullmatch(LOWERCASE_WORD_PATTERN, s):
        return s
    return str(_SQLITE_PERF_DEFAULTS[JOURNAL_MODE])


def _sanitize_synchronous(value: object) -> str | int:
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_ROUTE_LEVEL:
        return value
    s = str(value).lower().strip()
    if s in _ALLOWED_SYNCHRONOUS_STR:
        if s in {"0", "1", "2", "3"}:
            return int(s)
        if re.fullmatch(LOWERCASE_WORD_PATTERN, s):
            return s
    d = _SQLITE_PERF_DEFAULTS[SYNCHRONOUS]
    return d if isinstance(d, int) and not isinstance(d, bool) else str(d)


def _sanitize_int_pragma(
    value: object,
    default: int,
    *,
    min_v: int,
    max_v: int,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return default
    try:
        i = int(value)
    except (TypeError, ValueError):
        return default
    if not min_v <= i <= max_v:
        return default
    return i

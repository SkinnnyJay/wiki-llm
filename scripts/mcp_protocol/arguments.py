"""Filter, coerce and validate the arguments of a tool call."""

from __future__ import annotations

from typing import Any

from lib import text_formats
from script_common import TRUTHY_VALUES, TYPE_KEY

FALSY_VALUES = (text_formats.FALSE_TEXT, "0", "no")
SCHEMA_BOOLEAN = "boolean"
SCHEMA_INTEGER = "integer"


def _as_boolean(value: Any) -> bool | None:
    """The boolean a client meant, or None when it cannot be read as one."""
    if isinstance(value, str):
        v = value.strip().lower()
        if v in TRUTHY_VALUES:
            return True
        return False if v in FALSY_VALUES else None
    if isinstance(value, (int, float)):
        return bool(value)
    return None


def _coerce_types(filtered: dict[str, Any], props: dict[str, Any]) -> str | None:
    """Coerce declared booleans and integers in place; returns an error message."""
    for key, value in list(filtered.items()):
        declared = props.get(key, {}).get(TYPE_KEY)
        if declared == SCHEMA_BOOLEAN:
            flag = _as_boolean(value)
            if flag is None:
                return f"Invalid boolean for {key}: {value!r}"
            filtered[key] = flag
        elif declared == SCHEMA_INTEGER and not isinstance(value, int):
            try:
                filtered[key] = int(value)
            except (ValueError, TypeError):
                return f"Invalid integer for {key}: {value!r}"
    return None


def _missing_required(filtered: dict[str, Any], schema: dict[str, Any]) -> str | None:
    for req in schema.get("required") or []:
        if req not in filtered:
            return f"Missing required argument: {req}"
    return None


def _outside_enum(filtered: dict[str, Any], schema: dict[str, Any]) -> str | None:
    for prop, spec in (schema.get("properties") or {}).items():
        allowed = spec.get("enum") if isinstance(spec, dict) else None
        if not allowed or prop not in filtered:
            continue
        value = str(filtered[prop]).lower()
        if value not in allowed:
            return f"Invalid {prop}: {value!r} (use {'|'.join(allowed)})"
    return None


def _prepare_tool_arguments(
    tool_name: str, raw_args: dict[str, Any], schema: dict[str, Any]
) -> tuple[dict[str, Any], str | None]:
    """
    Filter to declared properties, coerce integers, validate required.
    Returns (args, error_message).
    """
    props = schema.get("properties") or {}
    filtered = {k: v for k, v in raw_args.items() if k in props}
    error = (
        _coerce_types(filtered, props)
        or _missing_required(filtered, schema)
        or _outside_enum(filtered, schema)
    )
    return filtered, error

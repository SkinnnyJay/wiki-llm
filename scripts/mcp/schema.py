"""Builders for MCP tool specs and the JSON schemas of their arguments."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def tool(
    handler: Callable[..., dict[str, Any]],
    description: str,
    input_schema: dict[str, Any],
    *,
    mutates: bool,
    gate: str | None = None,
) -> dict[str, Any]:
    """One registry entry; ``gate`` names the ``mcp`` config flag that enables the tool."""
    gated = {} if gate is None else {"gate": gate}
    return {
        **gated,
        "description": description,
        "input_schema": input_schema,
        "handler": handler,
        "mutates": mutates,
    }


def object_schema(
    properties: dict[str, Any] | None = None, required: list[str] | None = None
) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "object", "properties": properties or {}}
    if required is not None:
        schema["required"] = required
    return schema


def _typed(json_type: str, description: str | None) -> dict[str, Any]:
    if description is None:
        return {"type": json_type}
    return {"type": json_type, "description": description}


def string(description: str | None = None) -> dict[str, Any]:
    return _typed("string", description)


def integer(description: str | None = None) -> dict[str, Any]:
    return _typed("integer", description)


def boolean(description: str | None = None) -> dict[str, Any]:
    return _typed("boolean", description)


def enum_string(values: list[str], description: str, default: str | None = None) -> dict[str, Any]:
    schema = {"type": "string", "enum": values, "description": description}
    if default is not None:
        schema["default"] = default
    return schema


def string_list(description: str) -> dict[str, Any]:
    return {"type": "array", "items": string(), "description": description}

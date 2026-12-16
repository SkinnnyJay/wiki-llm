"""Argument shapes shared by the tool handlers."""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from typing import Any


def spread_params(
    params_type: type,
) -> Callable[[Callable[[Any], dict[str, Any]]], Callable[..., dict[str, Any]]]:
    """Let a handler take one dataclass while callers still pass its fields as arguments.

    The MCP server and library callers see the dataclass fields as the handler's signature.
    """

    def decorate(body: Callable[[Any], dict[str, Any]]) -> Callable[..., dict[str, Any]]:
        @functools.wraps(body)
        def handler(*args: Any, **kwargs: Any) -> dict[str, Any]:
            try:
                params = params_type(*args, **kwargs)
            except TypeError as e:
                message = str(e).replace(f"{params_type.__name__}.__init__", body.__name__)
                raise TypeError(message) from None
            return body(params)

        returns = inspect.signature(body).return_annotation
        handler.__signature__ = inspect.signature(params_type).replace(  # type: ignore[attr-defined]
            return_annotation=returns
        )
        return handler

    return decorate


def split_csv(value: str) -> list[str]:
    """The non-blank entries of a comma-separated argument."""
    return [t.strip() for t in value.split(",") if t.strip()]

"""Argument names, request headers and response fields that several adapters share."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lib import fields
from lib.choices import FLAG_LIMIT

from ingest.constants import PATH_KEY

PATH_ARG = PATH_KEY
LIMIT_FLAG = FLAG_LIMIT
MODEL_FLAG = "--model"
HTTP_POST = "POST"
JSON_MIME = "application/json"
TEXT_KEY = fields.TEXT
CONTENT_KEY = fields.CONTENT
ANTHROPIC_SDK = "anthropic"


def require_file(path: Path) -> Path:
    """Resolve ``path``, exiting when it is not a regular file."""
    resolved = path.resolve()
    if not resolved.is_file():
        raise SystemExit(f"Not a file: {resolved}")
    return resolved


def require_api_key_value(value: str | None, env_name: str, detail: str = "") -> str:
    """Return the API key read from ``env_name``, exiting with ``detail`` when unset."""
    if not value:
        raise SystemExit(f"Missing {env_name}{detail}")
    return value


def bearer_json_headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}", "Content-Type": JSON_MIME}


def user_messages(content: Any) -> list[dict[str, Any]]:
    """A chat ``messages`` list holding one user turn."""
    return [{"role": fields.USER, CONTENT_KEY: content}]


def first_choice_content(choices: list[Any]) -> str:
    """Message text of the first choice in an OpenAI-shaped chat response."""
    return (choices[0].get(fields.MESSAGE) or {}).get(CONTENT_KEY) or ""


def item_title(item: dict[str, Any]) -> str:
    return item.get(fields.TITLE) or "(no title)"

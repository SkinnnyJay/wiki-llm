"""Ask an API or CLI model to rerank and return its cleaned reply."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from typing import Any

from benchmarks.harness.cli_pool import PersistentCLIPool
from benchmarks.harness.rerank_text import _openai_chat_message_text, _strip_rerank_model_output
from benchmarks.keys import (
    CONTENT,
    HTTP_POST,
    INVOKE_ANTHROPIC_API,
    INVOKE_OPENAI_API,
    JSON_MIME,
    MESSAGE,
    ROLE,
    ROLE_USER,
    TEXT,
)

ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"
OPENAI_CHAT_URL = "https://api.openai.com/v1/chat/completions"
ANTHROPIC_VERSION = "2023-06-01"
ANTHROPIC_TIMEOUT_SECONDS = 90
OPENAI_TIMEOUT_SECONDS = 120
MAX_REPLY_TOKENS = 256
CONTENT_TYPE_HEADER = "content-type"
API_ERRORS = (urllib.error.URLError, KeyError, ValueError, IndexError, OSError, TypeError)


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int) -> Any:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={**headers, CONTENT_TYPE_HEADER: JSON_MIME},
        method=HTTP_POST,
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def _user_messages(prompt: str) -> list[dict[str, str]]:
    return [{ROLE: ROLE_USER, CONTENT: prompt}]


def _ask_anthropic(prompt: str, api_key: str, model: str) -> str:
    result = _post_json(
        ANTHROPIC_MESSAGES_URL,
        {"model": model, "max_tokens": MAX_REPLY_TOKENS, "messages": _user_messages(prompt)},
        {"x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION},
        ANTHROPIC_TIMEOUT_SECONDS,
    )
    return _strip_rerank_model_output(result[CONTENT][0][TEXT])


def _ask_openai(prompt: str, api_key: str, model: str) -> str:
    result = _post_json(
        OPENAI_CHAT_URL,
        {
            "model": model,
            "messages": _user_messages(prompt),
            "max_tokens": MAX_REPLY_TOKENS,
            "temperature": 0,
        },
        {"Authorization": f"Bearer {api_key}"},
        OPENAI_TIMEOUT_SECONDS,
    )
    msg = (result.get("choices") or [{}])[0].get(MESSAGE) or {}
    return _strip_rerank_model_output(_openai_chat_message_text(msg))


API_BACKENDS = {
    INVOKE_ANTHROPIC_API: ("Anthropic", _ask_anthropic),
    INVOKE_OPENAI_API: ("OpenAI", _ask_openai),
}


def ask_api(invoke: str, prompt: str, *, api_key: str, model: str, tag: str) -> str | None:
    label, ask = API_BACKENDS[invoke]
    try:
        return ask(prompt, api_key, model)
    except API_ERRORS as exc:
        print(f"[{tag}] {label} API error: {exc}", file=sys.stderr)
        return None


def ask_cli(
    prompt: str,
    argv: list[str],
    *,
    timeout_s: int,
    pool: PersistentCLIPool | None,
    report_errors: bool,
) -> str | None:
    if pool is not None:
        raw = pool.invoke(prompt, timeout_s=timeout_s)
        return _strip_rerank_model_output((raw or "").strip())
    try:
        proc = subprocess.run(
            argv,
            input=prompt,
            text=True,
            capture_output=True,
            timeout=timeout_s,
            env=os.environ.copy(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        if report_errors:
            print(f"[rerank] CLI error: {exc}", file=sys.stderr)
        return None
    raw = _strip_rerank_model_output((proc.stdout or "").strip())
    if proc.returncode != 0 and not raw:
        raw = _strip_rerank_model_output((proc.stderr or "").strip())
    return raw

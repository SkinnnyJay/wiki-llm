from __future__ import annotations

import json
import os
from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import Any, ClassVar
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from lib import fields
from lib.choices import FLAG_MODE
from lib.http_defaults import USER_AGENT
from lib.paths import raw_destination

from ingest.adapters._common import (
    CONTENT_KEY,
    HTTP_POST,
    JSON_MIME,
    first_choice_content,
    item_title,
    require_api_key_value,
    user_messages,
)
from ingest.base import Adapter, AdapterMeta, IngestResult
from ingest.config import api_key_env_name
from ingest.constants import INTEGRATIONS_KEY, OUT_FLAG
from ingest.emit import RawEmission, emit_raw

_BRAVE_API = "https://api.search.brave.com/res/v1"

_ADAPTER_ID = "brave"
_API_KEY_ENV = "BRAVE_SEARCH_API_KEY"
_MODE_WEB = "web"
_MODE_NEWS = "news"
_MODE_LLM_CONTEXT = "llm-context"
_MODE_ANSWERS = "answers"
_MODES = (_MODE_WEB, _MODE_NEWS, _MODE_LLM_CONTEXT, _MODE_ANSWERS)
_DEFAULT_COUNT = 10
_RESULTS_KEY = "results"
_NEWS_FILTERS = ("freshness",)
_WEB_FILTERS = (*_NEWS_FILTERS, "goggles")


def _get(endpoint: str, params: dict, api_key: str) -> Any:
    qs = urlencode(params)
    req = Request(
        f"{_BRAVE_API}/{endpoint}?{qs}",
        headers={
            "X-Subscription-Token": api_key,
            "Accept": JSON_MIME,
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except (HTTPError, URLError) as e:
        raise SystemExit(f"Brave Search API error ({endpoint}): {e}") from e


def _post(endpoint: str, payload: dict, api_key: str) -> Any:
    body = json.dumps(payload).encode()
    req = Request(
        f"{_BRAVE_API}/{endpoint}",
        data=body,
        headers={
            "X-Subscription-Token": api_key,
            "Content-Type": JSON_MIME,
            "Accept": JSON_MIME,
            "User-Agent": USER_AGENT,
        },
        method=HTTP_POST,
    )
    try:
        with urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except (HTTPError, URLError) as e:
        raise SystemExit(f"Brave Search API error ({endpoint}): {e}") from e


def _results(container: dict) -> list:
    return container.get(_RESULTS_KEY) or []


def _url_and_age(result: dict) -> tuple[str, str]:
    return result.get("url") or "", result.get("age") or ""


def _description(result: dict) -> str:
    return result.get(fields.DESCRIPTION) or ""


def _format_web(data: dict, query: str, count: int) -> str:
    results = _results(data.get(_MODE_WEB) or {})
    lines = [f"# Brave Web Search\n\nQuery: `{query}`  Count: {count}\n\n---\n"]
    for r in results:
        url, age = _url_and_age(r)
        lines.append(f"## {item_title(r)}\n\n- URL: {url}\n- Age: {age}\n\n{_description(r)}\n")
        for snip in r.get("extra_snippets") or []:
            lines.append(f"> {snip}\n")
        lines.append("")
    return "\n".join(lines)


def _format_news(data: dict, query: str, count: int) -> str:
    results = _results(data.get(_MODE_NEWS) or {})
    lines = [f"# Brave News Search\n\nQuery: `{query}`  Count: {count}\n\n---\n"]
    for r in results:
        url, age = _url_and_age(r)
        src = (r.get("meta_url") or {}).get("hostname") or ""
        lines.append(
            f"## {item_title(r)}\n\n- Source: {src}  Age: {age}\n- URL: {url}"
            f"\n\n{_description(r)}\n\n"
        )
    return "\n".join(lines)


def _format_llm_context(data: dict, query: str) -> str:
    """LLM-context endpoint returns pre-extracted page content — best for RAG grounding."""
    lines = [
        f"# Brave LLM Context\n\nQuery: `{query}`\n",
        "*Pre-extracted web content optimised for LLM grounding.*\n\n---\n",
    ]
    for r in _results(data):
        url, age = _url_and_age(r)
        content = r.get(CONTENT_KEY) or _description(r)
        lines.append(f"## {item_title(r)}\n\n- URL: {url}  Age: {age}\n\n{content}\n\n---\n")
    return "\n".join(lines)


def _format_answers(data: dict, query: str) -> str:
    """AI-grounded answer from Brave Answers endpoint (OpenAI-compatible response)."""
    choices = data.get("choices") or []
    content = ""
    if choices:
        content = first_choice_content(choices)
    citations = data.get("citations") or []
    lines = [f"# Brave Answers\n\nQuery: `{query}`\n\n---\n\n{content.strip()}\n"]
    if citations:
        lines.append("\n## Citations\n")
        for c in citations:
            lines.append(f"- {c}")
    return "\n".join(lines) + "\n"


def _search_params(query: str, ns: Namespace, filters: tuple[str, ...]) -> dict:
    params: dict = {"q": query, "count": ns.count}
    for name in filters:
        value = getattr(ns, name)
        if value:
            params[name] = value
    return params


def _fetch_markdown(query: str, ns: Namespace, api_key: str) -> str:
    """Call the endpoint for ``ns.mode`` and render its response."""
    mode = ns.mode
    if mode == _MODE_WEB:
        data = _get("web/search", _search_params(query, ns, _WEB_FILTERS), api_key)
        return _format_web(data, query, ns.count)
    if mode == _MODE_NEWS:
        data = _get("news/search", _search_params(query, ns, _NEWS_FILTERS), api_key)
        return _format_news(data, query, ns.count)
    if mode == _MODE_LLM_CONTEXT:
        data = _get("llm/context", _search_params(query, ns, _NEWS_FILTERS), api_key)
        return _format_llm_context(data, query)
    if mode == _MODE_ANSWERS:
        payload = {
            "messages": user_messages(query),
            "model": _ADAPTER_ID,
            "stream": False,
        }
        return _format_answers(_post("chat/completions", payload, api_key), query)
    raise SystemExit(f"Unknown mode {mode!r}")


def _arg_parser(default_mode: str, default_count: int) -> ArgumentParser:
    p = ArgumentParser(prog="llm-wiki ingest brave")
    p.add_argument("query_parts", nargs="*", help="Search query words")
    p.add_argument("--query", "-q", help="Search query (alternative to positional)")
    p.add_argument(
        FLAG_MODE,
        choices=_MODES,
        default=default_mode,
        help=f"API mode (default: {default_mode})",
    )
    p.add_argument(
        "--count",
        type=int,
        default=default_count,
        help=f"Number of results (default: {default_count})",
    )
    p.add_argument("--freshness", help="Date filter, e.g. pd (past day), pw, pm, py")
    p.add_argument("--goggles", help="Brave Goggles URL or inline goggle for custom ranking")
    p.add_argument(OUT_FLAG, type=Path, help="Output path under raw/")
    return p


class BraveSearchAdapter(Adapter):
    """
    Search the web via Brave Search API.

    Modes:
      web          Ranked web results with snippets (default)
      news         News articles with freshness filtering
      llm-context  Pre-extracted page content optimised for LLM RAG grounding
      answers      AI-grounded answer with citations (OpenAI SDK compatible)

    Requires: BRAVE_SEARCH_API_KEY
    Get a free key: https://api.search.brave.com
    """

    id: ClassVar[str] = _ADAPTER_ID
    label: ClassVar[str] = (
        "Brave Search API — web/news/llm-context/answers modes (BRAVE_SEARCH_API_KEY)"
    )
    META: ClassVar[AdapterMeta] = AdapterMeta(
        api_key_env=_API_KEY_ENV,
        setup_hint=(
            "Get free key: https://api.search.brave.com  |  "
            "Modes: web | news | llm-context (RAG) | answers"
        ),
    )
    CONFIG_SCHEMA: ClassVar[dict[str, Any]] = {
        "default_mode": _MODE_LLM_CONTEXT,
        "default_count": _DEFAULT_COUNT,
    }

    @classmethod
    def setup_checks(cls, cfg_slice: dict[str, Any]) -> list[str]:
        env = api_key_env_name(cfg_slice, _API_KEY_ENV)
        if not os.environ.get(env):
            return [f"Set {env}  (free key: https://api.search.brave.com)"]
        return []

    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        slice_ = (cfg.get(INTEGRATIONS_KEY) or {}).get(_ADAPTER_ID) or {}
        env_name = api_key_env_name(slice_, _API_KEY_ENV)
        api_key = require_api_key_value(
            os.environ.get(env_name),
            env_name,
            ". Get a free key at https://api.search.brave.com "
            "then: llm-wiki integrations set-key brave <key>",
        )

        default_mode = slice_.get("default_mode") or _MODE_LLM_CONTEXT
        default_count = int(slice_.get("default_count") or _DEFAULT_COUNT)
        p = _arg_parser(default_mode, default_count)
        ns = p.parse_args(argv)

        query = ns.query or " ".join(ns.query_parts).strip()
        if not query:
            p.error("Provide a search query")

        md = _fetch_markdown(query, ns, api_key)
        slug = query.lower().replace(" ", "_")[:50]
        default_out = Path(f"research/brave_{ns.mode}_{slug}.md")
        dest = raw_destination(vault, ns.out or default_out)
        return emit_raw(
            vault,
            dest.relative_to(vault / "raw"),
            RawEmission(body=md, source=str(ns.query), backend="brave-api"),
        )

from __future__ import annotations

import json
import os
from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import Any, ClassVar
from urllib.error import HTTPError, URLError

from lib.paths import raw_destination
from lib.url_safety import safe_request, validate_https_api_host

from ingest.adapters._common import (
    HTTP_POST,
    MODEL_FLAG,
    bearer_json_headers,
    first_choice_content,
    require_api_key_value,
    user_messages,
)
from ingest.base import Adapter, AdapterMeta, IngestResult
from ingest.config import api_key_env_name
from ingest.constants import (
    DECODE_ERRORS,
    INTEGRATIONS_KEY,
    OUT_FLAG,
    TEXT_ENCODING,
)
from ingest.emit import RawEmission, emit_raw

_PERPLEXITY_API_HOSTS = frozenset({"api.perplexity.ai"})
_ADAPTER_ID = "perplexity"
_API_KEY_ENV = "PERPLEXITY_API_KEY"


def _arg_parser() -> ArgumentParser:
    p = ArgumentParser(prog="llm-wiki ingest perplexity")
    p.add_argument(
        "prompt_parts",
        nargs="*",
        help="Prompt text (or use --prompt-file)",
    )
    p.add_argument("--prompt-file", type=Path, help="Read prompt from this file")
    p.add_argument(OUT_FLAG, type=Path, help="Relative path under raw/")
    p.add_argument(MODEL_FLAG, default=None, help="Override config model (e.g. sonar-pro)")
    return p


def _read_prompt(ns: Namespace) -> str:
    if ns.prompt_file:
        prompt = ns.prompt_file.read_text(encoding=TEXT_ENCODING, errors=DECODE_ERRORS).strip()
    else:
        prompt = " ".join(ns.prompt_parts).strip()
    if not prompt:
        raise SystemExit("Provide a prompt or --prompt-file")
    return prompt


def _ask(base: str, api_key: str, model: str, prompt: str) -> Any:
    payload = json.dumps({"model": model, "messages": user_messages(prompt)}).encode()
    try:
        body, _final, _ct = safe_request(
            f"{base}/v1/sonar",
            method=HTTP_POST,
            data=payload,
            context="ingest perplexity",
            timeout=120,
            headers=bearer_json_headers(api_key),
        )
        return json.loads(body.decode())
    except (HTTPError, URLError) as e:
        raise SystemExit(f"Perplexity request failed: {e}") from e


def _render(data: Any, model: str, prompt: str) -> str:
    choices = data.get("choices") or []
    if not choices:
        raise SystemExit(f"Unexpected Perplexity response (no choices): {json.dumps(data)[:500]}")
    content = first_choice_content(choices)
    citations = data.get("citations") or []
    lines = [
        f"# Perplexity ({model})\n",
        f"Prompt:\n\n{prompt}\n",
        "---\n\n",
        content.strip(),
        "\n",
    ]
    if citations:
        lines.append("\n## Citations\n\n")
        for c in citations:
            lines.append(f"- {c}\n")
    return "".join(lines)


class PerplexityAdapter(Adapter):
    id: ClassVar[str] = _ADAPTER_ID
    label: ClassVar[str] = "Research prompt via Perplexity Sonar API (PERPLEXITY_API_KEY)"

    META: ClassVar[AdapterMeta] = AdapterMeta(
        api_key_env=_API_KEY_ENV,
        setup_hint="Get key: https://www.perplexity.ai/settings/api",
    )
    CONFIG_SCHEMA: ClassVar[dict[str, Any]] = {
        "model": "sonar",
    }

    @classmethod
    def setup_checks(cls, cfg_slice: dict[str, Any]) -> list[str]:
        env = api_key_env_name(cfg_slice, _API_KEY_ENV)
        if not os.environ.get(env):
            return [f"Set {env} for Perplexity"]
        return []

    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        slice_ = cfg.get(INTEGRATIONS_KEY, {}).get(_ADAPTER_ID) or {}
        env_name = api_key_env_name(slice_, _API_KEY_ENV)
        api_key = require_api_key_value(os.environ.get(env_name), env_name)
        base = validate_https_api_host(
            slice_.get("api_base_url"),
            default_host="api.perplexity.ai",
            allowed_hosts=_PERPLEXITY_API_HOSTS,
            integration_name="integrations.perplexity",
        ).rstrip("/")
        default_model = slice_.get("model") or "sonar"

        ns = _arg_parser().parse_args(argv)
        prompt = _read_prompt(ns)
        model = ns.model or default_model
        body = _render(_ask(base, api_key, model, prompt), model, prompt)

        stem = (ns.out and ns.out.stem) or "perplexity-query"
        dest = raw_destination(vault, ns.out or Path(f"research/{stem}.md"))
        return emit_raw(
            vault,
            dest.relative_to(vault / "raw"),
            RawEmission(body=body, source=str(prompt), backend="perplexity-api"),
        )

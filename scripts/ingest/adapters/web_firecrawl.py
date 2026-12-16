from __future__ import annotations

import json
import os
import shutil
import subprocess
from argparse import ArgumentParser
from pathlib import Path
from typing import Any, ClassVar
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse

from lib.url_safety import (
    safe_fetch,
    safe_request,
    validate_https_api_host,
    validate_public_http_url,
)

from ingest.adapters._common import (
    HTTP_POST,
    bearer_json_headers,
    require_api_key_value,
)
from ingest.base import Adapter, AdapterMeta, IngestResult
from ingest.config import api_key_env_name
from ingest.constants import INTEGRATIONS_KEY, OUT_FLAG
from ingest.emit import RawEmission, emit_raw

_FIRECRAWL_API_HOSTS = frozenset({"api.firecrawl.dev"})
_CLI_NAME = "firecrawl"
_API_KEY_ENV = "FIRECRAWL_API_KEY"
_MARKDOWN = "markdown"
_DATA_KEY = "data"


class FirecrawlAdapter(Adapter):
    id: ClassVar[str] = _CLI_NAME
    label: ClassVar[str] = (
        "Scrape URL via Firecrawl CLI (preferred) or REST API fallback (requires FIRECRAWL_API_KEY)"
    )

    META: ClassVar[AdapterMeta] = AdapterMeta(
        api_key_env=_API_KEY_ENV,
        setup_hint=(
            "Get key: https://firecrawl.dev/app/api-keys  |  "
            "Or: npm install -g firecrawl-cli && firecrawl login"
        ),
    )
    CONFIG_SCHEMA: ClassVar[dict[str, Any]] = {
        "api_base_url": "https://api.firecrawl.dev",
        "prefer_cli": True,
    }

    @classmethod
    def setup_checks(cls, cfg_slice: dict[str, Any]) -> list[str]:
        env = api_key_env_name(cfg_slice, _API_KEY_ENV)
        has_key = bool(os.environ.get(env))
        has_cli = bool(shutil.which(_CLI_NAME))
        if not has_key and not has_cli:
            return [f"Set {env} (REST API) or install firecrawl CLI: npm install -g firecrawl-cli"]
        return []

    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        slice_ = cfg.get(INTEGRATIONS_KEY, {}).get(_CLI_NAME) or {}
        p = ArgumentParser(prog="llm-wiki ingest firecrawl")
        p.add_argument("url")
        p.add_argument(OUT_FLAG, type=Path)
        ns = p.parse_args(argv)
        validate_public_http_url(ns.url, context="ingest firecrawl")
        # Preflight the redirect chain with our SSRF policy. Firecrawl may still follow
        # redirects itself; see docs/THREAT-MODEL.md.
        try:
            safe_fetch(ns.url, context="ingest firecrawl (preflight)", max_bytes=1024)
        except Exception as e:
            # SystemExit is a BaseException, so policy violations propagate past this handler.
            raise SystemExit(f"ingest firecrawl (preflight): {e}") from e

        prefer_cli = slice_.get("prefer_cli", True)
        has_cli = bool(shutil.which(_CLI_NAME))

        degraded: str | None = None
        if prefer_cli and has_cli:
            backend = "firecrawl-cli"
            md = self._fetch_via_cli(ns.url)
        else:
            backend = "firecrawl-api"
            md, degraded = self._fetch_via_api(ns.url, slice_)

        if ns.out:
            rel = Path(ns.out)
        else:
            slug = urlparse(ns.url).netloc.replace(":", "_") or "page"
            rel = Path("firecrawl") / f"{slug}.md"

        return emit_raw(
            vault,
            rel,
            RawEmission(
                body=f"# {ns.url}\n\n{md}\n",
                source=ns.url,
                backend=backend,
                degraded=degraded,
            ),
        )

    def _fetch_via_cli(self, url: str) -> str:
        """Use the locally installed firecrawl CLI to scrape a URL."""
        result = subprocess.run(
            [_CLI_NAME, "scrape", url, "--format", _MARKDOWN],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            raise SystemExit(
                f"firecrawl CLI failed (rc={result.returncode}): {result.stderr.strip()}"
            )
        output = result.stdout.strip()
        if not output:
            raise SystemExit("firecrawl CLI returned empty output")
        if output.startswith("{"):
            try:
                data = json.loads(output)
                return data.get(_MARKDOWN) or data.get(_DATA_KEY, {}).get(_MARKDOWN) or output
            except json.JSONDecodeError:
                pass
        return output

    def _fetch_via_api(self, url: str, slice_: dict[str, Any]) -> tuple[str, str | None]:
        """Fall back to the Firecrawl REST API when CLI is unavailable."""
        env_name = api_key_env_name(slice_, _API_KEY_ENV)
        api_key = require_api_key_value(
            os.environ.get(env_name),
            env_name,
            " and no firecrawl CLI found. Run: npm install -g firecrawl-cli && firecrawl login",
        )
        base = validate_https_api_host(
            slice_.get("api_base_url"),
            default_host="api.firecrawl.dev",
            allowed_hosts=_FIRECRAWL_API_HOSTS,
            integration_name="integrations.firecrawl",
        )
        payload = json.dumps({"url": url, "formats": [_MARKDOWN]}).encode()
        try:
            body, _final, _ct = safe_request(
                f"{base.rstrip('/')}/v1/scrape",
                method=HTTP_POST,
                data=payload,
                context="ingest firecrawl",
                timeout=120,
                headers=bearer_json_headers(api_key),
            )
            data = json.loads(body.decode())
        except (HTTPError, URLError) as e:
            raise SystemExit(f"Firecrawl API request failed: {e}") from e
        markdown = (data.get(_DATA_KEY) or {}).get(_MARKDOWN)
        if markdown:
            return markdown, None
        return json.dumps(data, indent=2), "firecrawl API returned no markdown field"

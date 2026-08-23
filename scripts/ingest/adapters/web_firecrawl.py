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

from ingest.base import Adapter, AdapterMeta, IngestResult
from ingest.emit import RawEmission, emit_raw

_FIRECRAWL_API_HOSTS = frozenset({"api.firecrawl.dev"})


class FirecrawlAdapter(Adapter):
    id: ClassVar[str] = "firecrawl"
    label: ClassVar[str] = (
        "Scrape URL via Firecrawl CLI (preferred) or REST API fallback "
        "(requires FIRECRAWL_API_KEY)"
    )

    META: ClassVar[AdapterMeta] = AdapterMeta(
        api_key_env="FIRECRAWL_API_KEY",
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
        env = cfg_slice.get("api_key_env") or "FIRECRAWL_API_KEY"
        has_key = bool(os.environ.get(env))
        has_cli = bool(shutil.which("firecrawl"))
        if not has_key and not has_cli:
            return [f"Set {env} (REST API) or install firecrawl CLI: npm install -g firecrawl-cli"]
        return []

    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        slice_ = cfg.get("integrations", {}).get("firecrawl") or {}
        p = ArgumentParser(prog="llm-wiki ingest firecrawl")
        p.add_argument("url")
        p.add_argument("--out", type=Path)
        ns = p.parse_args(argv)
        validate_public_http_url(ns.url, context="ingest firecrawl")
        # Preflight redirect chain with our SSRF policy. Firecrawl's cloud/CLI may
        # still follow redirects independently — see docs/THREAT-MODEL.md residual.
        try:
            safe_fetch(ns.url, context="ingest firecrawl (preflight)", max_bytes=1024)
        except Exception as e:
            # NB: SystemExit derives from BaseException, so policy violations
            # propagate past this handler on their own. Only network errors land here.
            raise SystemExit(f"ingest firecrawl (preflight): {e}") from e

        prefer_cli = slice_.get("prefer_cli", True)
        has_cli = bool(shutil.which("firecrawl"))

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
            # A fixed `firecrawl/page.md` meant every --out-less ingest overwrote
            # the previous one, and post_ingest then re-pointed the dedup index at
            # only the latest body. Slug the host like url/playwright do.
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
            ["firecrawl", "scrape", url, "--format", "markdown"],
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
        # CLI may write JSON; if so, extract markdown field
        if output.startswith("{"):
            try:
                data = json.loads(output)
                return (
                    data.get("markdown")
                    or data.get("data", {}).get("markdown")
                    or output
                )
            except json.JSONDecodeError:
                pass
        return output

    def _fetch_via_api(self, url: str, slice_: dict[str, Any]) -> tuple[str, str | None]:
        """Fall back to the Firecrawl REST API when CLI is unavailable."""
        env_name = slice_.get("api_key_env") or "FIRECRAWL_API_KEY"
        api_key = os.environ.get(env_name)
        if not api_key:
            raise SystemExit(
                f"Missing {env_name} and no firecrawl CLI found. "
                "Run: npm install -g firecrawl-cli && firecrawl login"
            )
        base = validate_https_api_host(
            slice_.get("api_base_url"),
            default_host="api.firecrawl.dev",
            allowed_hosts=_FIRECRAWL_API_HOSTS,
            integration_name="integrations.firecrawl",
        )
        payload = json.dumps({"url": url, "formats": ["markdown"]}).encode()
        try:
            body, _final, _ct = safe_request(
                f"{base.rstrip('/')}/v1/scrape",
                method="POST",
                data=payload,
                context="ingest firecrawl",
                timeout=120,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
            )
            data = json.loads(body.decode())
        except (HTTPError, URLError) as e:
            raise SystemExit(f"Firecrawl API request failed: {e}") from e
        markdown = (data.get("data") or {}).get("markdown")
        if markdown:
            return markdown, None
        # Keep the payload (it is often the API's error object) but stop calling
        # it a successful scrape.
        return json.dumps(data, indent=2), "firecrawl API returned no markdown field"

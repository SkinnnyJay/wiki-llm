from __future__ import annotations

import sys
from argparse import ArgumentParser
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import urlparse

from lib.paths import raw_destination
from lib.url_safety import validate_public_http_url

from ingest.adapters.playwright_egress import (
    DEFAULT_TIMEOUT_SECONDS,
    _RequestGuard,
    launch_options,
    refused_proxy_port,
)
from ingest.adapters.url import _strip_html
from ingest.base import Adapter, AdapterMeta, IngestResult
from ingest.constants import OUT_FLAG
from ingest.emit import RawEmission, emit_raw

_NAME = "playwright"


def _playwright_import_ok() -> bool:
    try:
        import playwright  # noqa: F401 - availability probe
    except ImportError:
        return False
    return True


class PlaywrightAdapter(Adapter):
    id: ClassVar[str] = _NAME
    label: ClassVar[str] = (
        "Fetch URL with headless Chromium (Playwright) — JS-heavy pages; "
        "requires: pip install playwright && playwright install chromium"
    )

    META: ClassVar[AdapterMeta] = AdapterMeta(
        setup_hint=(
            "pip install playwright && playwright install chromium  |  "
            "Optional: Playwright MCP in Cursor/Claude for interactive browsing "
            "(separate from vault MCP)"
        ),
        requires=(_NAME, "chromium"),
        notes="Same raw/ markdown shape as url and firecrawl.",
    )

    @classmethod
    def setup_checks(cls, cfg_slice: dict[str, Any]) -> list[str]:
        if not _playwright_import_ok():
            return [
                "pip install playwright && playwright install chromium  "
                "(headless browser fetch; optional Playwright MCP in the editor is separate)"
            ]
        return []

    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        p = ArgumentParser(prog="llm-wiki ingest playwright")
        p.add_argument("url")
        p.add_argument(OUT_FLAG, type=Path)
        p.add_argument(
            "--timeout",
            type=int,
            default=DEFAULT_TIMEOUT_SECONDS,
            metavar="SEC",
            help=f"Navigation timeout in seconds (default: {DEFAULT_TIMEOUT_SECONDS})",
        )
        ns = p.parse_args(argv)
        validate_public_http_url(ns.url, context="ingest playwright")

        if not _playwright_import_ok():
            raise SystemExit(
                "Playwright is not installed. Run: pip install playwright && playwright "
                "install chromium"
            )

        from playwright.sync_api import sync_playwright

        print(f"playwright: loading {ns.url!r} ...", file=sys.stderr)
        timeout_ms = max(5_000, min(ns.timeout * 1000, 300_000))

        with sync_playwright() as pw, refused_proxy_port() as proxy_port:
            browser = pw.chromium.launch(**launch_options(proxy_port))
            try:
                context = browser.new_context(service_workers="block")
                guard = _RequestGuard(timeout_ms)
                context.route("**/*", guard.handle)
                page = context.new_page()
                page.set_default_timeout(timeout_ms)
                final_url = guard.navigate(page, ns.url)
                title = (page.title() or "").strip() or "Source"
                html = page.content()
            finally:
                browser.close()

        text = _strip_html(html)
        if not text.strip():
            text = "(no text extracted after HTML strip — page may be empty or blocked)"

        md = f"# {title}\n\nURL: {final_url}\n\n---\n\n{text}\n"

        if ns.out:
            dest = raw_destination(vault, ns.out)
        else:
            slug = urlparse(ns.url).netloc.replace(":", "_") + ".md"
            dest = raw_destination(vault, Path(_NAME) / slug)

        return emit_raw(
            vault,
            dest.relative_to(vault / "raw"),
            RawEmission(body=md, source=str(ns.url), backend=_NAME),
        )

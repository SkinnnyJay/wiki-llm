from __future__ import annotations

import re
import sys
from argparse import ArgumentParser
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import urljoin, urlparse

from lib.paths import raw_destination
from lib.url_safety import (
    DEFAULT_MAX_REDIRECTS,
    REDIRECT_STATUS_CODES,
    validate_public_http_url,
)

from ingest.adapters.url import _strip_html
from ingest.base import Adapter, AdapterMeta, IngestResult
from ingest.constants import OUT_FLAG
from ingest.emit import RawEmission, emit_raw

DEFAULT_TIMEOUT_SECONDS = 90
_NAME = "playwright"


def _playwright_import_ok() -> bool:
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False
    return True


_DOTTED_QUAD = re.compile(
    r"(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
)


def _is_unambiguous(url: str) -> bool:
    """True when Python and Playwright's WHATWG parser must read the same host.

    The address check parses with ``urlparse`` but Playwright parses again, so
    backslashes, credentials, encoded hosts and short or octal IPv4 forms are refused.
    """
    if not url.isascii() or "\\" in url or any(c <= " " or c == "\x7f" for c in url):
        return False
    match = re.match(r"(?i)https?://(\[[0-9a-f:.]+\]|[a-z0-9._-]+)(?::\d{0,5})?(?=[/?#]|$)", url)
    if match is None:
        return False
    host = match.group(1)
    if host.startswith("["):
        return True
    last = host.rstrip(".").rsplit(".", 1)[-1].lower()
    if last.isdigit() or last.startswith("0x"):
        return _DOTTED_QUAD.fullmatch(host) is not None
    return True


def _is_allowed(url: str) -> bool:
    if not _is_unambiguous(url):
        print(f"playwright: blocked request: ambiguous URL {url!r}", file=sys.stderr)
        return False
    try:
        validate_public_http_url(url, context="ingest playwright")
    except SystemExit as exc:
        print(f"playwright: blocked request: {exc}", file=sys.stderr)
        return False
    return True


def _origin(url: str) -> tuple[str, str | None, int | None]:
    parsed = urlparse(url)
    default_port = {"http": 80, "https": 443}.get(parsed.scheme)
    return (parsed.scheme, parsed.hostname, parsed.port or default_port)


class _RequestGuard:
    """Check every HTTP request, including each redirect hop, before it is sent.

    Chromium does not hand redirected requests back to route handlers, so each
    response is fetched with redirects off and every Location is checked here.
    The main page follows redirects by navigating again. Anything else follows
    only same-origin redirects: following one across origins from here would
    forward credentials and file the answer under the wrong origin.
    WebSocket traffic is not covered.
    """

    def __init__(self, timeout_ms: int = DEFAULT_TIMEOUT_SECONDS * 1000) -> None:
        self._timeout_ms = timeout_ms
        self._redirect: str | None = None
        self._main_frame: Any = None

    def _is_main_navigation(self, request: Any) -> bool:
        if not request.is_navigation_request():
            return False
        try:
            return request.frame is self._main_frame
        except Exception:  # a popup's first request has no frame yet
            return False

    def handle(self, route: Any) -> None:
        request = route.request
        url: str = request.url
        for _ in range(DEFAULT_MAX_REDIRECTS + 1):
            if not _is_allowed(url):
                break
            try:
                response = route.fetch(url=url, max_redirects=0, timeout=self._timeout_ms)
            except Exception as exc:  # playwright is optional, so its Error type is too
                print(
                    f"playwright: request failed: {url!r}: {str(exc).splitlines()[:1]}",
                    file=sys.stderr,
                )
                break
            location = response.headers.get("location")
            if response.status not in REDIRECT_STATUS_CODES or not location:
                route.fulfill(response=response)
                return
            if request.method not in ("GET", "HEAD"):
                break
            previous, url = url, urljoin(url, location)
            if self._is_main_navigation(request):
                # Navigate again from outside so the page gets the right base URL.
                if not _is_allowed(url):
                    break
                self._redirect = url
                route.fulfill(status=200, content_type="text/html", body="")
                return
            if _origin(url) != _origin(previous):
                print(
                    f"playwright: not following cross-origin redirect to {url!r}",
                    file=sys.stderr,
                )
                break
        route.abort()

    def navigate(self, page: Any, url: str) -> str:
        """Load ``url`` and return the address the page ended on."""
        self._main_frame = page.main_frame
        for _ in range(DEFAULT_MAX_REDIRECTS + 1):
            self._redirect = None
            try:
                page.goto(url, wait_until="domcontentloaded")
            except Exception as exc:
                raise SystemExit(f"ingest playwright: could not load {url!r}: {exc}") from exc
            if self._redirect is None:
                final_url = page.url or url
                validate_public_http_url(final_url, context="ingest playwright (final URL)")
                return final_url
            url = self._redirect
        raise SystemExit(f"ingest playwright: too many redirects (max {DEFAULT_MAX_REDIRECTS})")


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

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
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

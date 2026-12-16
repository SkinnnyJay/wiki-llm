"""Ingest must not write or send requests outside its boundary."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from ingest.adapters import playwright_egress as web_playwright
from lib.paths import raw_destination
from lib.url_safety_hop import HopResponse


def test_raw_symlink_leaving_the_vault_is_refused_before_writing(
    tmp_path: Path,
) -> None:
    vault, outside = tmp_path / "vault", tmp_path / "outside"
    vault.mkdir()
    outside.mkdir()
    (vault / "raw").symlink_to(outside, target_is_directory=True)

    with pytest.raises(SystemExit, match="leaves the vault"):
        raw_destination(vault, "sub/page.md")

    assert list(outside.iterdir()) == []


class _Route:
    """A Playwright route whose request is answered by the guard's own fetcher."""

    def __init__(self, url: str, redirects: dict[str, str], *, navigation: bool) -> None:
        self.main_frame = object()
        self.request = SimpleNamespace(
            url=url,
            method="GET",
            is_navigation_request=lambda: navigation,
            frame=self.main_frame,
            all_headers=lambda: {"cookie": "a=1", "host": "x", "accept-encoding": "br"},
            post_data_buffer=None,
        )
        self.redirects = redirects
        self.sent: list[str] = []
        self.timeouts: list[float] = []
        self.forwarded: list[dict[str, str]] = []
        self.outcome = ""

    def fetch(self, **_: Any) -> Any:
        raise AssertionError("route.fetch resolves the host again outside the SSRF check")

    def fetch_once(self, url: str, **options: Any) -> HopResponse:
        self.sent.append(url)
        self.timeouts.append(options["timeout"])
        self.forwarded.append(options["headers"])
        location = self.redirects.get(url)
        if location:
            return HopResponse(302, [("Location", location)], b"")
        return HopResponse(200, [("Content-Type", "text/html")], b"<p>ok</p>")

    def guard(self, timeout_ms: int | None = None) -> web_playwright._RequestGuard:
        if timeout_ms is None:
            return web_playwright._RequestGuard(fetch=self.fetch_once)
        return web_playwright._RequestGuard(timeout_ms, fetch=self.fetch_once)

    def fulfill(self, **_: Any) -> None:
        self.outcome = "fulfilled"

    def abort(self) -> None:
        self.outcome = "aborted"


def test_playwright_guard_fetches_with_the_configured_timeout() -> None:
    route = _Route("http://8.8.8.8/", {}, navigation=True)

    route.guard(120_000).handle(route)

    assert route.timeouts == [120.0]


@pytest.mark.parametrize("navigation", [True, False])
def test_playwright_redirect_to_a_private_address_is_never_requested(
    navigation: bool,
) -> None:
    start = "http://8.8.8.8/"
    route = _Route(start, {start: "http://127.0.0.1/admin"}, navigation=navigation)

    route.guard().handle(route)

    assert route.sent == [start]
    assert route.outcome == "aborted"


def test_playwright_request_to_a_private_address_is_never_sent() -> None:
    route = _Route("http://169.254.169.254/latest", {}, navigation=False)

    route.guard().handle(route)

    assert route.sent == []
    assert route.outcome == "aborted"


@pytest.mark.parametrize(
    ("target", "sent", "outcome"),
    [
        (
            "http://8.8.8.8/next",
            ["http://8.8.8.8/", "http://8.8.8.8/next"],
            "fulfilled",
        ),
        ("http://1.1.1.1/next", ["http://8.8.8.8/"], "aborted"),
    ],
)
def test_playwright_subresources_only_follow_same_origin_redirects(
    target: str, sent: list[str], outcome: str
) -> None:
    start = "http://8.8.8.8/"
    route = _Route(start, {start: target}, navigation=False)

    route.guard().handle(route)

    assert route.sent == sent
    assert route.outcome == outcome


@pytest.mark.parametrize(
    "location",
    [
        "http://127.0.0.1\\@8.8.8.8/",
        "http://user@8.8.8.8/",
        "http://0177.0.0.1/",
        "http://127.1/",
        "http://2130706433/",
        "http://0x7f.0.0.1/",
        "http://%31%32%37.0.0.1/",
        "http://\uff11\uff12\uff17.0.0.1/",
    ],
)
def test_playwright_refuses_redirects_that_two_url_parsers_could_read_differently(
    location: str,
) -> None:
    start = "http://8.8.8.8/"
    route = _Route(start, {start: location}, navigation=True)

    route.guard().handle(route)

    assert route.sent == [start]
    assert route.outcome == "aborted"


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/a?b=c@d",
        "http://8.8.8.8:8080/x",
        "http://[2606:4700::1111]/",
        "https://a-b.example.co.uk.",
    ],
)
def test_playwright_accepts_ordinary_urls(url: str) -> None:
    assert web_playwright._is_unambiguous(url)


def test_playwright_guard_forwards_browser_headers_but_not_transport_ones() -> None:
    route = _Route("http://8.8.8.8/", {}, navigation=True)

    route.guard().handle(route)

    assert route.outcome == "fulfilled"
    assert route.forwarded == [{"cookie": "a=1", "Accept-Encoding": "identity"}]


@pytest.mark.parametrize("navigation", [True, False])
def test_playwright_redirect_with_an_invalid_port_is_aborted(navigation: bool) -> None:
    start = "http://8.8.8.8/"
    route = _Route(start, {start: "http://8.8.8.8:99999/"}, navigation=navigation)

    route.guard().handle(route)

    assert route.sent == [start]
    assert route.outcome == "aborted"


def test_playwright_fulfil_never_grants_cors_the_upstream_did_not() -> None:
    plain = HopResponse(200, [("Content-Type", "text/plain")], b"")
    granted = HopResponse(200, [("Access-Control-Allow-Origin", "*")], b"")

    assert web_playwright._fulfil_headers(plain)["access-control-allow-origin"] not in (
        "*",
        "null",
    )
    assert web_playwright._fulfil_headers(granted)["access-control-allow-origin"] == "*"

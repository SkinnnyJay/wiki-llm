"""Ingest must not write or send requests outside its boundary."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from ingest.adapters import web_playwright
from lib.paths import raw_destination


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
    def __init__(self, url: str, redirects: dict[str, str], *, navigation: bool) -> None:
        self.main_frame = object()
        self.request = SimpleNamespace(
            url=url,
            method="GET",
            is_navigation_request=lambda: navigation,
            frame=self.main_frame,
        )
        self.redirects = redirects
        self.sent: list[str] = []
        self.timeouts: list[int] = []
        self.outcome = ""

    def fetch(self, *, url: str, max_redirects: int, timeout: int) -> Any:
        assert max_redirects == 0
        self.sent.append(url)
        self.timeouts.append(timeout)
        location = self.redirects.get(url)
        return SimpleNamespace(
            status=302 if location else 200,
            headers={"location": location} if location else {},
        )

    def fulfill(self, **_: Any) -> None:
        self.outcome = "fulfilled"

    def abort(self) -> None:
        self.outcome = "aborted"


def test_playwright_guard_fetches_with_the_configured_timeout() -> None:
    route = _Route("http://8.8.8.8/", {}, navigation=True)

    web_playwright._RequestGuard(120_000).handle(route)

    assert route.timeouts == [120_000]


@pytest.mark.parametrize("navigation", [True, False])
def test_playwright_redirect_to_a_private_address_is_never_requested(
    navigation: bool,
) -> None:
    start = "http://8.8.8.8/"
    route = _Route(start, {start: "http://127.0.0.1/admin"}, navigation=navigation)

    web_playwright._RequestGuard().handle(route)

    assert route.sent == [start]
    assert route.outcome == "aborted"


def test_playwright_request_to_a_private_address_is_never_sent() -> None:
    route = _Route("http://169.254.169.254/latest", {}, navigation=False)

    web_playwright._RequestGuard().handle(route)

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

    web_playwright._RequestGuard().handle(route)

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

    web_playwright._RequestGuard().handle(route)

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

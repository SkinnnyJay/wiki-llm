"""Chromium under the Playwright adapter's egress policy (opt-in: RUN_BROWSER_TESTS=1).

Pages are served by the pinned fetcher; traffic the route handler never sees
(WebSocket, preconnect, WebRTC) must not leave Chromium. Loopback only.
"""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import pytest

from tests.rebinding_servers import (
    HOST,
    INTERNAL,
    OPEN_PATH,
    OTHER_HOST,
    PUBLIC,
    only_public_is_allowed,
    scripted_resolver,
    two_hosts,
)

SETTLE_SECONDS = 2.0


@contextmanager
def _listeners() -> Iterator[tuple[int, int, list[str]]]:
    """A TCP listener on the internal address and a UDP one; ``seen`` logs any contact."""
    seen: list[str] = []
    tcp = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    tcp.bind((INTERNAL, 0))
    tcp.listen()
    udp.bind((PUBLIC, 0))
    tcp.settimeout(0.2)
    udp.settimeout(0.2)
    stop = threading.Event()

    def watch() -> None:
        while not stop.is_set():
            for sock, kind in ((tcp, "tcp"), (udp, "udp")):
                try:
                    if kind == "tcp":
                        sock.accept()[0].close()
                    else:
                        sock.recvfrom(2048)
                    seen.append(kind)
                except OSError:
                    pass

    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    try:
        yield int(tcp.getsockname()[1]), int(udp.getsockname()[1]), seen
    finally:
        stop.set()
        thread.join()
        tcp.close()
        udp.close()


def _page(tcp_port: int, udp_port: int) -> bytes:
    internal = f"[{INTERNAL}]:{tcp_port}"
    return f"""<html><head><title>public</title>
<link rel="preconnect" href="http://{internal}">
</head><body><p>public page</p><script>
try {{ new WebSocket("ws://{internal}/"); }} catch (e) {{}}
const pc = new RTCPeerConnection({{iceServers: [{{urls: "stun:{PUBLIC}:{udp_port}"}}]}});
pc.createDataChannel("x");
pc.createOffer().then((o) => pc.setLocalDescription(o));
</script></body></html>""".encode()


@pytest.mark.browser
def test_only_the_pinned_fetcher_reaches_the_network(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("playwright")
    from ingest.adapters.playwright_egress import (
        _RequestGuard,
        launch_options,
        refused_proxy_port,
    )
    from playwright.sync_api import sync_playwright

    only_public_is_allowed(monkeypatch)
    scripted_resolver(monkeypatch, [PUBLIC])
    with (
        _listeners() as (tcp_port, udp_port, seen),
        two_hosts(_page(tcp_port, udp_port)) as (port, public, internal),
        sync_playwright() as pw,
        refused_proxy_port() as proxy_port,
    ):
        browser = pw.chromium.launch(**launch_options(proxy_port))
        try:
            context = browser.new_context(service_workers="block")
            guard = _RequestGuard(30_000)
            context.route("**/*", guard.handle)
            page = context.new_page()
            final = guard.navigate(page, f"http://{HOST}:{port}/")
            text = page.inner_text("body")
            time.sleep(SETTLE_SECONDS)
        finally:
            browser.close()

    assert final == f"http://{HOST}:{port}/"
    assert "public page" in text
    assert public.hosts[:1] == [f"{HOST}:{port}"]
    assert internal.hosts == []
    assert seen == [], f"Chromium reached a listener directly: {seen}"


_CORS_PAGE = f"""<html><body><script>
const read = (path) => fetch(`http://{OTHER_HOST}:${{location.port}}${{path}}`)
  .then((r) => r.text()).then(() => "read", () => "blocked");
Promise.all([read("/closed"), read("{OPEN_PATH}")])
  .then(([closed, open]) => {{ window.cors = {{ closed, open }}; }});
</script></body></html>""".encode()


@pytest.mark.browser
def test_a_page_cannot_read_cross_origin_replies_that_grant_no_cors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("playwright")
    from ingest.adapters.playwright_egress import (
        _RequestGuard,
        launch_options,
        refused_proxy_port,
    )
    from playwright.sync_api import sync_playwright

    only_public_is_allowed(monkeypatch)
    scripted_resolver(monkeypatch, [PUBLIC])
    with (
        two_hosts(_CORS_PAGE) as (port, _, _),
        sync_playwright() as pw,
        refused_proxy_port() as proxy_port,
    ):
        browser = pw.chromium.launch(**launch_options(proxy_port))
        try:
            context = browser.new_context(service_workers="block")
            guard = _RequestGuard(30_000)
            context.route("**/*", guard.handle)
            page = context.new_page()
            guard.navigate(page, f"http://{HOST}:{port}/")
            page.wait_for_function("window.cors !== undefined", timeout=15_000)
            result = page.evaluate("window.cors")
        finally:
            browser.close()

    assert result == {"closed": "blocked", "open": "read"}

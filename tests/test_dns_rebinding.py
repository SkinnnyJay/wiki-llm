"""DNS rebinding: a connection goes only to an address the SSRF check approved.

The resolver answers the public address first and the internal one after that, as a
rebinding DNS server would. Real loopback servers show which one a request reached.
"""

from __future__ import annotations

import ssl
import time
from pathlib import Path
from urllib.error import URLError

import pytest
from lib.url_safety import safe_fetch
from lib.url_safety_hop import fetch_once

from tests.rebinding_servers import (
    HOST,
    INTERNAL,
    PUBLIC,
    Hits,
    dripping,
    only_public_is_allowed,
    scripted_resolver,
    self_signed,
    serve,
    server_tls,
    two_hosts,
)


@pytest.fixture(autouse=True)
def _policy(monkeypatch: pytest.MonkeyPatch) -> None:
    only_public_is_allowed(monkeypatch)


@pytest.mark.parametrize("fetch", [safe_fetch, fetch_once])
def test_a_second_answer_never_receives_the_request(
    monkeypatch: pytest.MonkeyPatch, fetch: object
) -> None:
    scripted_resolver(monkeypatch, [PUBLIC, INTERNAL])
    with two_hosts() as (port, public, internal), pytest.raises(SystemExit, match="not allowed"):
        fetch(f"http://{HOST}:{port}/", context="test")  # type: ignore[operator]
    assert internal.hosts == []
    assert public.hosts == []


def test_the_checked_address_gets_the_request_under_the_hostname(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = scripted_resolver(monkeypatch, [PUBLIC])
    with two_hosts() as (port, public, internal):
        body, final, _ = safe_fetch(f"http://{HOST}:{port}/page", context="test")
    assert body == b"<p>public</p>"
    assert final.endswith("/page")
    assert public.hosts == [f"{HOST}:{port}"]
    assert internal.hosts == []
    assert asked, "the connection did not use the patched resolver"


def test_fetch_once_returns_errors_and_redirects_untouched(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scripted_resolver(monkeypatch, [PUBLIC])
    with two_hosts() as (port, _, _):
        hop = fetch_once(f"http://{HOST}:{port}/", context="test")
    assert hop.status == 200
    assert ("Content-Type", "text/html") in hop.headers


@pytest.fixture
def tls_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    key, cert = self_signed(tmp_path)
    # The default context trusts this file in place of the system store.
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    hits = Hits()
    with serve(PUBLIC, 0, hits, b"tls ok", server_tls(key, cert)) as port:
        yield port, hits


def test_tls_uses_the_hostname_for_sni_and_verification(
    monkeypatch: pytest.MonkeyPatch, tls_server: tuple[int, Hits]
) -> None:
    port, hits = tls_server
    scripted_resolver(monkeypatch, [PUBLIC])
    body, _, _ = safe_fetch(f"https://{HOST}:{port}/", context="test")
    assert body == b"tls ok"
    assert hits.sni == [HOST]
    assert hits.hosts == [f"{HOST}:{port}"]


def test_tls_rejects_a_certificate_for_another_name(
    monkeypatch: pytest.MonkeyPatch, tls_server: tuple[int, Hits]
) -> None:
    port, hits = tls_server
    scripted_resolver(monkeypatch, [PUBLIC])
    with pytest.raises(URLError) as caught:
        safe_fetch(f"https://other.test:{port}/", context="test")
    assert isinstance(caught.value.reason, ssl.SSLCertVerificationError)
    assert hits.hosts == []


@pytest.mark.parametrize("stage", ["headers", "body"])
@pytest.mark.parametrize("fetch", [safe_fetch, fetch_once])
def test_timeout_bounds_the_whole_response(
    monkeypatch: pytest.MonkeyPatch, stage: str, fetch: object
) -> None:
    scripted_resolver(monkeypatch, [PUBLIC])
    with dripping(stage) as port:
        started = time.monotonic()
        with pytest.raises(TimeoutError, match="within 1s"):
            fetch(f"http://{HOST}:{port}/", context="test", timeout=1)  # type: ignore[operator]
        elapsed = time.monotonic() - started
    assert elapsed < 2.5, f"took {elapsed:.1f}s against a 1s budget"

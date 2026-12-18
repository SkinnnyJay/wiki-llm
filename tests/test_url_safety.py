"""URL validation for ingest (scheme + SSRF guards)."""

from __future__ import annotations

import pytest
from lib.url_safety import validate_https_api_host, validate_public_http_url


def test_rejects_file_scheme():
    with pytest.raises(SystemExit, match="only http"):
        validate_public_http_url("file:///etc/passwd")


def test_rejects_ftp():
    with pytest.raises(SystemExit, match="only http"):
        validate_public_http_url("ftp://example.com/x")


def test_rejects_loopback_literal():
    with pytest.raises(SystemExit, match="not allowed"):
        validate_public_http_url("http://127.0.0.1/")


def test_rejects_private_literal():
    with pytest.raises(SystemExit, match="not allowed"):
        validate_public_http_url("https://192.168.1.1/")


def test_https_api_host_defaults():
    assert (
        validate_https_api_host(
            None,
            default_host="api.firecrawl.dev",
            allowed_hosts=frozenset({"api.firecrawl.dev"}),
            integration_name="firecrawl",
        )
        == "https://api.firecrawl.dev"
    )


def test_https_api_host_allowlisted():
    b = validate_https_api_host(
        "https://api.firecrawl.dev",
        default_host="api.firecrawl.dev",
        allowed_hosts=frozenset({"api.firecrawl.dev"}),
        integration_name="firecrawl",
    )
    assert b == "https://api.firecrawl.dev"


def test_https_api_host_rejects_evil_host():
    with pytest.raises(SystemExit, match="not allowed"):
        validate_https_api_host(
            "https://evil.example.com",
            default_host="api.firecrawl.dev",
            allowed_hosts=frozenset({"api.firecrawl.dev"}),
            integration_name="firecrawl",
        )


def test_https_api_host_reports_invalid_port_as_policy_error():
    with pytest.raises(SystemExit, match="invalid port"):
        validate_https_api_host(
            "https://api.firecrawl.dev:not-a-port",
            default_host="api.firecrawl.dev",
            allowed_hosts=frozenset({"api.firecrawl.dev"}),
            integration_name="firecrawl",
        )


def test_public_resolves_to_public_ip(monkeypatch):
    import socket

    def fake_gai(host, port, *args, **kwargs):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("93.184.216.34", 443),
            )
        ]

    monkeypatch.setattr("lib.url_safety_pin.socket.getaddrinfo", fake_gai)
    assert validate_public_http_url("https://example.com/path").startswith("https://")


def test_public_resolves_to_loopback_blocked(monkeypatch):
    import socket

    def fake_gai(host, port, *args, **kwargs):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("127.0.0.1", 443),
            )
        ]

    monkeypatch.setattr("lib.url_safety_pin.socket.getaddrinfo", fake_gai)
    with pytest.raises(SystemExit, match="resolves to"):
        validate_public_http_url("https://example.com/")


@pytest.mark.parametrize(
    "ip",
    [
        "100.64.0.1",
        "::ffff:100.64.0.1",
        "192.88.99.1",
        "fec0::1",
        "64:ff9b::7f00:1",
        "64:ff9b::a00:1",
        "2002:7f00:1::",
        "2001:db8::1",
        "2001:0:4136:e378::1",
        "::127.0.0.1",
        "224.0.0.1",
        "240.0.0.1",
        "198.18.0.1",
        "fe80::1%en0",
        "ff02::1",
        "not-an-ip",
    ],
)
def test_non_global_addresses_are_blocked(ip: str) -> None:
    from lib.url_safety_peer import _is_blocked_ssrf_ip

    assert _is_blocked_ssrf_ip(ip)


@pytest.mark.parametrize(
    "ip", ["8.8.8.8", "100.128.0.1", "2606:4700:4700::1111", "64:ff9b::808:808"]
)
def test_public_addresses_and_nat64_of_public_ipv4_are_allowed(ip: str) -> None:
    from lib.url_safety_peer import _is_blocked_ssrf_ip

    assert not _is_blocked_ssrf_ip(ip)


@pytest.mark.parametrize("url", ["http://8.8.8.8:99999/", "http://8.8.8.8:0/", "http://8.8.8.8:x/"])
def test_invalid_ports_are_refused(url: str) -> None:
    with pytest.raises(SystemExit, match="invalid port"):
        validate_public_http_url(url)

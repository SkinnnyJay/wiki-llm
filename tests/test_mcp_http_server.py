"""Availability boundaries for the HTTP MCP bridge."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler

import pytest
from mcp_sse import BoundedMCPHTTPServer


class _FakeRequest:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_mcp_http_server_rejects_connections_when_worker_capacity_is_full() -> None:
    server = BoundedMCPHTTPServer(
        ("127.0.0.1", 0),
        BaseHTTPRequestHandler,
        max_workers=1,
    )
    request = _FakeRequest()
    try:
        assert server._worker_slots.acquire(blocking=False)

        server.process_request(request, ("127.0.0.1", 12345))

        assert request.closed is True
    finally:
        server._worker_slots.release()
        server.server_close()


def test_loopback_predicate_is_defined_once() -> None:
    """It was written out verbatim twice inside run_sse_server, and the second
    copy was provably-True-dead whenever sse_require_loopback was on."""
    import inspect

    import mcp_sse

    src = inspect.getsource(mcp_sse)
    assert src.count('("localhost", "::1", "127.0.0.1")') == 1


@pytest.mark.parametrize(
    "host,expected",
    [
        ("127.0.0.1", True),
        ("localhost", True),
        ("::1", True),
        ("127.0.0.5", True),
        ("0.0.0.0", False),
        ("192.168.1.10", False),
        ("example.com", False),
        ("", False),
    ],
)
def test_is_loopback_host(host: str, expected: bool) -> None:
    from mcp_sse import is_loopback_host

    assert is_loopback_host(host) is expected

"""Availability boundaries for the HTTP MCP bridge."""

from __future__ import annotations

import logging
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
    """The loopback predicate has one definition."""
    import inspect

    from mcp_protocol import http_policy

    src = inspect.getsource(http_policy)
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


class _EchoServer:
    def get_logger(self) -> logging.Logger:
        return logging.getLogger("test-mcp-http")

    def handle_request(self, request: dict[str, object]) -> dict[str, object]:
        return {"jsonrpc": "2.0", "id": request.get("id"), "result": "ok"}


def _post(port: int, headers: dict[str, str]) -> int:
    import http.client

    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    body = '{"jsonrpc": "2.0", "id": 1, "method": "ping"}'
    conn.request("POST", "/mcp", body, {"Content-Type": "application/json", **headers})
    status = conn.getresponse().status
    conn.close()
    return status


@pytest.mark.parametrize(
    "headers,status",
    [
        ({}, 200),
        ({"Host": "localhost:8000", "Origin": "http://127.0.0.1:3000"}, 200),
        ({"Host": "evil.example.com:8000"}, 403),
        ({"Origin": "http://evil.example.com"}, 403),
        ({"Origin": "null"}, 403),
    ],
)
def test_tokenless_loopback_server_rejects_foreign_host_and_origin(
    headers: dict[str, str], status: int
) -> None:
    import threading

    from mcp_protocol.http_handler import Bridge, bound_handler

    bridge = Bridge("", _EchoServer(), local_only=True)
    httpd = BoundedMCPHTTPServer(("127.0.0.1", 0), bound_handler(bridge))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        assert _post(httpd.server_address[1], headers) == status
    finally:
        httpd.shutdown()
        thread.join(5)
        httpd.server_close()

"""Connections that go only to an address the SSRF check approved.

``socket.create_connection`` resolves the host again, so a hostname whose DNS answer
changes after it was checked (DNS rebinding) could reach a private address. Here the
connection does its own lookup, rejects it unless every answer is public, and connects
to those checked answers only. The request keeps the hostname, so the Host header, TLS
SNI and certificate verification still use the name, not the address.
"""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from typing import Any
from urllib.error import HTTPError
from urllib.request import HTTPHandler, HTTPSHandler, Request

from lib.url_safety_peer import _is_blocked_ssrf_ip

AddrInfo = tuple[Any, ...]
_SOCKADDR = 4


def resolve_public_addresses(host: str, port: int | None, context: str) -> list[AddrInfo]:
    """Resolve ``host`` once; fail unless it resolves and every answer is public.

    Returns the ``getaddrinfo`` entries, so a caller can connect to exactly these.
    """
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise SystemExit(f"{context}: could not resolve host {host!r}: {e}") from e
    for info in infos:
        ip_str = str(info[_SOCKADDR][0])
        if _is_blocked_ssrf_ip(ip_str):
            raise SystemExit(
                f"{context}: host {host!r} resolves to {ip_str}, which is not allowed "
                "(private network, loopback, link-local, or cloud metadata)."
            )
    if not infos:
        raise SystemExit(f"{context}: no addresses resolved for {host!r}")
    return infos


def _connect_checked(
    address: tuple[str, int],
    timeout: Any = socket._GLOBAL_DEFAULT_TIMEOUT,  # pyright: ignore[reportAttributeAccessIssue]
    source_address: tuple[str, int] | None = None,
) -> socket.socket:
    """Drop-in for ``socket.create_connection`` that connects only to checked answers."""
    host, port = address
    last_error: OSError | None = None
    for family, socktype, proto, _, sockaddr in resolve_public_addresses(host, port, "connect"):
        sock = socket.socket(family, socktype, proto)
        try:
            if timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:  # pyright: ignore[reportAttributeAccessIssue]
                sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(sockaddr)
        except OSError as e:
            sock.close()
            last_error = e
            continue
        return sock
    raise last_error or OSError(f"could not connect to {host!r}")


class Deadline:
    """A total time budget for one request, headers and body included.

    A socket timeout bounds each read, not the whole response, so a server that sends a
    byte at a time could hold a request open indefinitely. When the budget runs out, a
    timer shuts the connection's socket down, which ends any blocked read.
    """

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self._at = time.monotonic() + seconds
        self._timers: list[threading.Timer] = []

    def remaining(self) -> float:
        return self._at - time.monotonic()

    def check(self, context: str) -> None:
        if self.remaining() <= 0:
            raise TimeoutError(f"{context}: no complete response within {self.seconds:g}s")

    def watch(self, sock: socket.socket) -> None:
        timer = threading.Timer(max(self.remaining(), 0.0), _shut_down, (sock,))
        timer.daemon = True
        self._timers.append(timer)
        timer.start()

    def cancel(self) -> None:
        for timer in self._timers:
            timer.cancel()


def _shut_down(sock: socket.socket) -> None:
    """Ends blocked reads. A socket whose file is already closed raises and is ignored."""
    # The plain socket method, so an SSLSocket's state is left to the reading thread.
    with suppress(OSError):
        socket.socket.shutdown(sock, socket.SHUT_RDWR)


_active = threading.local()


def current_deadline() -> Deadline | None:
    return getattr(_active, "deadline", None)


@contextmanager
def total_deadline(seconds: float, context: str) -> Iterator[Deadline]:
    """Run one request under a total budget; an error after it ran out is a TimeoutError."""
    deadline = Deadline(seconds)
    previous, _active.deadline = current_deadline(), deadline
    try:
        yield deadline
    except HTTPError:
        raise
    except (OSError, HTTPException):
        deadline.check(context)
        raise
    finally:
        _active.deadline = previous
        deadline.cancel()


def open_timeout(context: str) -> float:
    """Seconds left for the next connect or read; raises once the budget is spent."""
    deadline = current_deadline()
    if deadline is None:
        raise RuntimeError("open_timeout outside total_deadline")
    deadline.check(context)
    return deadline.remaining()


def check_deadline(context: str) -> None:
    deadline = current_deadline()
    if deadline is not None:
        deadline.check(context)


def _watch(conn: HTTPConnection) -> None:
    # The socket itself: urllib drops ``conn.sock`` once headers are read, while the
    # response keeps reading the body from this same socket.
    deadline = current_deadline()
    if deadline is not None and conn.sock is not None:
        deadline.watch(conn.sock)


class _PinnedHTTPConnection(HTTPConnection):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._create_connection = _connect_checked

    def connect(self) -> None:
        super().connect()
        _watch(self)


class _PinnedHTTPSConnection(HTTPSConnection):
    """``HTTPSConnection.connect`` wraps this socket with ``server_hostname=self.host``."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._create_connection = _connect_checked

    def connect(self) -> None:
        super().connect()
        _watch(self)


class PinnedHTTPHandler(HTTPHandler):
    """``HTTPHandler`` whose sockets connect only to checked addresses."""

    def http_open(self, req: Request) -> Any:
        return self.do_open(_PinnedHTTPConnection, req)


class PinnedHTTPSHandler(HTTPSHandler):
    """``HTTPSHandler`` whose sockets connect only to checked addresses."""

    def https_open(self, req: Request) -> Any:
        return self.do_open(
            _PinnedHTTPSConnection,
            req,
            context=self._context,  # pyright: ignore[reportAttributeAccessIssue]
        )

"""Loopback servers and a scripted resolver for the DNS rebinding tests.

127.0.0.1 plays a public host and [::1] (same port) an internal one: the test policy
blocks every address except 127.0.0.1. No request leaves the machine.
"""

from __future__ import annotations

import socket
import ssl
import subprocess
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

PUBLIC = "127.0.0.1"
INTERNAL = "::1"
HOST = "rebind.test"
OTHER_HOST = "other.test"
# The one path whose replies grant CORS to every origin.
OPEN_PATH = "/open"


@dataclass
class Hits:
    """What each server saw: the Host header, plus the SNI name for TLS."""

    hosts: list[str] = field(default_factory=list)
    sni: list[str | None] = field(default_factory=list)


def _handler(hits: Hits, body: bytes) -> type[BaseHTTPRequestHandler]:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            hits.hosts.append(self.headers.get("Host", ""))
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            if self.path == OPEN_PATH:
                self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: Any) -> None:
            return None

    return _Handler


class _V6Server(ThreadingHTTPServer):
    address_family = socket.AF_INET6


@contextmanager
def serve(address: str, port: int, hits: Hits, body: bytes, tls: ssl.SSLContext | None = None):
    server_cls = _V6Server if ":" in address else ThreadingHTTPServer
    try:
        server = server_cls((address, port), _handler(hits, body))
    except OSError as e:
        pytest.skip(f"cannot listen on [{address}]:{port}: {e}")
    if tls is not None:
        tls.sni_callback = lambda _sock, name, _ctx: hits.sni.append(name)
        server.socket = tls.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield int(server.server_address[1])
    finally:
        server.shutdown()
        server.server_close()


def scripted_resolver(monkeypatch: pytest.MonkeyPatch, answers: list[str]) -> list[str]:
    """Answer lookups of ``HOST`` with each of ``answers`` in turn, then the last one."""
    real = socket.getaddrinfo
    asked: list[str] = []

    def fake(host: Any, port: Any, *args: Any, **kwargs: Any) -> list[Any]:
        if host not in (HOST, OTHER_HOST):
            return real(host, port, *args, **kwargs)
        address = answers[min(len(asked), len(answers) - 1)]
        asked.append(address)
        if ":" in address:
            return [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", (address, port or 0, 0, 0))]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port or 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake)
    return asked


def only_public_is_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Treat 127.0.0.1 as the one public address, wherever the policy is looked up."""

    def blocked(ip: str) -> bool:
        return ip != PUBLIC

    for module in ("lib.url_safety", "lib.url_safety_peer", "lib.url_safety_pin"):
        monkeypatch.setattr(f"{module}._is_blocked_ssrf_ip", blocked, raising=False)


def free_port_on_both() -> int:
    """A port free on 127.0.0.1 (the internal server then takes it on [::1])."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((PUBLIC, 0))
        return int(sock.getsockname()[1])


def self_signed(tmp: Path) -> tuple[Path, Path]:
    """A throwaway certificate for ``HOST`` made with the openssl CLI."""
    key, cert = tmp / "key.pem", tmp / "cert.pem"
    try:
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256"]
            + ["-nodes", "-keyout", str(key), "-out", str(cert), "-days", "1"]
            + ["-subj", f"/CN={HOST}", "-addext", f"subjectAltName=DNS:{HOST}"],
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError) as e:
        pytest.skip(f"openssl unavailable: {e}")
    return key, cert


def server_tls(key: Path, cert: Path) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    return context


@contextmanager
def two_hosts(public_body: bytes = b"<p>public</p>") -> Iterator[tuple[int, Hits, Hits]]:
    """The public server and the internal one, on the same port."""
    port = free_port_on_both()
    public, internal = Hits(), Hits()
    with serve(PUBLIC, port, public, public_body), serve(INTERNAL, port, internal, b"secret"):
        yield port, public, internal


DRIP_INTERVAL_S = 0.2


@contextmanager
def dripping(stage: str) -> Iterator[int]:
    """A server on ``PUBLIC`` that sends one byte at a time, in the headers or the body."""
    head = b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 4096\r\n\r\n"
    stop = threading.Event()
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind((PUBLIC, 0))
    listener.listen()

    def drip(conn: socket.socket) -> None:
        with conn:
            conn.recv(65536)
            if stage == "body":
                conn.sendall(head)
            payload = head if stage == "headers" else b"x" * 4096
            for byte in payload:
                if stop.wait(DRIP_INTERVAL_S):
                    return
                try:
                    conn.sendall(bytes([byte]))
                except OSError:
                    return

    def accept() -> None:
        while not stop.is_set():
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            threading.Thread(target=drip, args=(conn,), daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()
    try:
        yield int(listener.getsockname()[1])
    finally:
        stop.set()
        listener.close()

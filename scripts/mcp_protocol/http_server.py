"""Threaded HTTP server with a cap on concurrent work."""

from __future__ import annotations

import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import cast

MCP_HTTP_MAX_WORKERS = 32
MCP_HTTP_CLIENT_TIMEOUT_SECONDS = 15.0


class BoundedMCPHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP server with bounded concurrent work and read timeouts."""

    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        request_handler: type[BaseHTTPRequestHandler],
        *,
        max_workers: int = MCP_HTTP_MAX_WORKERS,
    ) -> None:
        if max_workers <= 0:
            raise ValueError("max_workers must be positive")
        self._worker_slots = threading.BoundedSemaphore(max_workers)
        super().__init__(server_address, request_handler)

    def get_request(self) -> tuple[socket.socket, tuple[str, int]]:
        request, client_address = cast(
            tuple[socket.socket, tuple[str, int]],
            super().get_request(),
        )
        request.settimeout(MCP_HTTP_CLIENT_TIMEOUT_SECONDS)
        return request, client_address

    def process_request(self, request: socket.socket, client_address: tuple[str, int]) -> None:
        if not self._worker_slots.acquire(blocking=False):
            request.close()
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._worker_slots.release()
            raise

    def process_request_thread(
        self, request: socket.socket, client_address: tuple[str, int]
    ) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._worker_slots.release()

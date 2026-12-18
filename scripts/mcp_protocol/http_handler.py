"""POST handler that authenticates, parses and answers one JSON-RPC request."""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler
from typing import Any, ClassVar, cast

from script_common import MESSAGE_KEY

from mcp_protocol.envelopes import INVALID_REQUEST, PARSE_ERROR, SERVER_ERROR, error_response
from mcp_protocol.http_policy import is_loopback_origin

# Cap POST body size (Content-Length) to avoid memory exhaustion.
_MAX_HTTP_JSON_BYTES = 32 * 1024 * 1024
CONTENT_TYPE = "Content-Type"
CONTENT_LENGTH = "Content-Length"
JSON_MIME = "application/json"
JSON_MIME_UTF8 = "application/json; charset=utf-8"
BEARER_PREFIX = "bearer "

HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_BAD_REQUEST = 400
HTTP_UNAUTHORIZED = 401
HTTP_FORBIDDEN = 403
HTTP_NOT_FOUND = 404
HTTP_TOO_LARGE = 413


@dataclass
class Bridge:
    """What a request handler needs from the running MCP server."""

    auth_token: str
    mcp_server: Any
    # Without a token only this machine may call; Host and Origin must say so, which
    # stops a web page from reaching the server through DNS rebinding.
    local_only: bool = False


class MCPHTTPHandler(BaseHTTPRequestHandler):
    bridge: ClassVar[Bridge]

    def do_POST(self) -> None:
        if self.path not in ("/", "/mcp"):
            self.send_error(HTTP_NOT_FOUND, "POST / or /mcp only")
            return
        if self.bridge.local_only and not self._from_local_page():
            forbidden = error_response(None, SERVER_ERROR, "Forbidden host or origin")
            self._send_json(HTTP_FORBIDDEN, forbidden)
            return
        if not self._authorized():
            unauthorized = error_response(None, SERVER_ERROR, "Unauthorized")
            self._send_json(HTTP_UNAUTHORIZED, unauthorized)
            return
        request = self._read_request()
        if request is None:
            return
        response = self._dispatch(request)
        if response is None:
            # JSON-RPC notifications get no response body.
            self.send_response(HTTP_NO_CONTENT)
            self.end_headers()
            return
        self._send_json(HTTP_OK, response)

    def log_message(self, fmt: str, *args: object) -> None:
        self.bridge.mcp_server.get_logger().debug("%s - %s", self.address_string(), fmt % args)

    def _from_local_page(self) -> bool:
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if not is_loopback_origin(host):
            return False
        return origin is None or is_loopback_origin(origin)

    def _authorized(self) -> bool:
        token = self.bridge.auth_token
        if not token:
            return True
        auth = self.headers.get("Authorization", "")
        got = ""
        if auth.lower().startswith(BEARER_PREFIX):
            got = auth[len(BEARER_PREFIX) :].strip()
        if not got:
            got = self.headers.get("X-LLM-Wiki-Token", "") or ""
        return _token_matches(got, token)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header(CONTENT_TYPE, JSON_MIME_UTF8)
        self.send_header(CONTENT_LENGTH, str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _reject_body(self, code: int, message: str) -> None:
        self.send_response(HTTP_BAD_REQUEST)
        self.send_header(CONTENT_TYPE, JSON_MIME)
        self.end_headers()
        error = {"jsonrpc": "2.0", "error": {"code": code, MESSAGE_KEY: message}}
        self.wfile.write(json.dumps(error).encode())

    def _content_length(self) -> int | None:
        """The declared body size, or None after answering an unusable one."""
        try:
            length = int(self.headers.get(CONTENT_LENGTH, "0") or 0)
        except ValueError:
            length = -1
        if 0 <= length <= _MAX_HTTP_JSON_BYTES:
            return length
        message = f"Invalid or oversized Content-Length (max {_MAX_HTTP_JSON_BYTES} bytes)"
        status = HTTP_TOO_LARGE if length > _MAX_HTTP_JSON_BYTES else HTTP_BAD_REQUEST
        self._send_json(status, error_response(None, INVALID_REQUEST, message))
        return None

    def _read_request(self) -> dict[str, Any] | None:
        """The JSON-RPC object in the body, or None after answering a bad one."""
        length = self._content_length()
        if length is None:
            return None
        raw = self.rfile.read(length) if length else b"{}"
        try:
            decoded = cast(object, json.loads(raw.decode()))
        except json.JSONDecodeError:
            self._reject_body(PARSE_ERROR, "Invalid JSON")
            return None
        if not isinstance(decoded, dict):
            self._reject_body(INVALID_REQUEST, "JSON-RPC request must be an object")
            return None
        return cast(dict[str, Any], decoded)

    def _dispatch(self, request: dict[str, Any]) -> dict[str, Any] | None:
        server = self.bridge.mcp_server
        try:
            return server.handle_request(request)
        except Exception:
            raw_request_id = request.get("id")
            rid = (
                raw_request_id
                if isinstance(raw_request_id, (str, int, float))
                and not isinstance(raw_request_id, bool)
                else None
            )
            raw_method = request.get("method")
            meth = raw_method if isinstance(raw_method, str) else None
            server.get_logger().exception(
                server.log_line("mcp http handle_request failed", request_id=rid, method=meth),
                extra=server.log_extra(request_id=rid, method=meth),
            )
            return error_response(rid, SERVER_ERROR, "Server error — see logs")


def _token_matches(got: str, expected: str) -> bool:
    """Compare tokens via SHA-256 digests to avoid length leaks."""
    dig_got = hashlib.sha256(got.encode()).digest()
    dig_want = hashlib.sha256(expected.encode()).digest()
    return hmac.compare_digest(dig_got, dig_want)


def bound_handler(bridge: Bridge) -> type[MCPHTTPHandler]:
    """A handler class tied to one server's token and request functions."""

    class BoundMCPHTTPHandler(MCPHTTPHandler):
        pass

    BoundMCPHTTPHandler.bridge = bridge
    return BoundMCPHTTPHandler

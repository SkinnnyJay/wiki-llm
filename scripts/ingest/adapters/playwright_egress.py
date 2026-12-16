"""Network policy for the Playwright adapter.

Chromium resolves hostnames itself, and Playwright's ``route.fetch`` resolves them again
in the Playwright driver, so neither can be held to the address the SSRF check approved.
Instead every request the page makes is intercepted and answered from ``fetch_once``,
whose socket connects only to a checked address. Chromium itself is pointed at a proxy
port that refuses connections, so traffic that is not intercepted (WebSockets,
preconnects, prefetches) cannot reach the network at all.
"""

from __future__ import annotations

import re
import socket
import sys
import zlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.client import HTTPException
from typing import Any
from urllib.error import URLError
from urllib.parse import urljoin, urlparse

from lib.fields import HOST
from lib.text_formats import LOOPBACK_HOST
from lib.url_safety import (
    DEFAULT_MAX_BYTES,
    DEFAULT_MAX_REDIRECTS,
    REDIRECT_STATUS_CODES,
    validate_public_http_url,
)
from lib.url_safety_hop import HopResponse, fetch_once

DEFAULT_TIMEOUT_SECONDS = 90
_CONTEXT = "ingest playwright"
_IDENTITY = "identity"
_MS_PER_SECOND = 1000
_SET_COOKIE = "set-cookie"
_CONTENT_ENCODING = "content-encoding"
_ALLOW_ORIGIN = "access-control-allow-origin"
_NO_ORIGIN = "https://cors-not-granted.invalid"
# Set by the client or the transport, or describing bytes this module re-encodes.
_REQUEST_HEADERS_DROPPED = frozenset(
    {HOST, "connection", "keep-alive", "content-length", "transfer-encoding", "te", "upgrade"}
    | {"accept-encoding", "proxy-authorization", "trailer"}
)
_RESPONSE_HEADERS_DROPPED = frozenset(
    {"connection", "keep-alive", "content-length", "transfer-encoding", _CONTENT_ENCODING}
)
_GZIP_WBITS = 16 + zlib.MAX_WBITS
_WBITS = {"gzip": _GZIP_WBITS, "x-gzip": _GZIP_WBITS, "deflate": zlib.MAX_WBITS}

Fetcher = Callable[..., HopResponse]

_DOTTED_QUAD = re.compile(
    r"(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
)


def _is_unambiguous(url: str) -> bool:
    """True when Python and Playwright's WHATWG parser must read the same host.

    The address check parses with ``urlparse`` but Playwright parses again, so
    backslashes, credentials, encoded hosts and short or octal IPv4 forms are refused.
    """
    if not url.isascii() or "\\" in url or any(c <= " " or c == "\x7f" for c in url):
        return False
    match = re.match(r"(?i)https?://(\[[0-9a-f:.]+\]|[a-z0-9._-]+)(?::\d{0,5})?(?=[/?#]|$)", url)
    if match is None:
        return False
    host = match.group(1)
    if host.startswith("["):
        return True
    last = host.rstrip(".").rsplit(".", 1)[-1].lower()
    if last.isdigit() or last.startswith("0x"):
        return _DOTTED_QUAD.fullmatch(host) is not None
    return True


def _is_allowed(url: str) -> bool:
    if not _is_unambiguous(url):
        print(f"playwright: blocked request: ambiguous URL {url!r}", file=sys.stderr)
        return False
    try:
        validate_public_http_url(url, context=_CONTEXT)
    except SystemExit as exc:
        print(f"playwright: blocked request: {exc}", file=sys.stderr)
        return False
    return True


def _origin(url: str) -> tuple[str, str | None, int | None]:
    parsed = urlparse(url)
    default_port = {"http": 80, "https": 443}.get(parsed.scheme)
    return (parsed.scheme, parsed.hostname, parsed.port or default_port)


def _forwarded_headers(request: Any) -> dict[str, str]:
    """The browser's request headers (cookies included), minus transport-level ones."""
    headers: dict[str, str] = request.all_headers()
    kept = {k: v for k, v in headers.items() if k.lower() not in _REQUEST_HEADERS_DROPPED}
    kept = {k: v for k, v in kept.items() if not k.startswith(":")}
    kept["Accept-Encoding"] = _IDENTITY
    return kept


def _header(hop: HopResponse, name: str) -> str | None:
    return next((v for k, v in hop.headers if k.lower() == name), None)


def _decoded_body(hop: HopResponse) -> bytes:
    """The body without content-encoding; the server should not use one, but may."""
    encoding = (_header(hop, _CONTENT_ENCODING) or _IDENTITY).strip().lower()
    if encoding == _IDENTITY:
        return hop.body
    wbits = _WBITS.get(encoding)
    if wbits is None:
        raise ValueError(f"unsupported content-encoding {encoding!r}")
    decoder = zlib.decompressobj(wbits)
    body = decoder.decompress(hop.body, DEFAULT_MAX_BYTES + 1)
    if len(body) > DEFAULT_MAX_BYTES:
        raise ValueError(f"decoded body exceeds {DEFAULT_MAX_BYTES} bytes")
    return body


def _fulfil_headers(hop: HopResponse) -> dict[str, str]:
    """Playwright takes a dict; it splits ``set-cookie`` on newlines, so keep each one."""
    merged: dict[str, str] = {}
    for name, value in hop.headers:
        key = name.lower()
        if key in _RESPONSE_HEADERS_DROPPED:
            continue
        separator = "\n" if key == _SET_COOKIE else ", "
        merged[key] = f"{merged[key]}{separator}{value}" if key in merged else value
    # Playwright fills in a missing allow-origin with the requester's origin (and allows
    # credentials), which would let the page read any cross-origin reply. A value no
    # origin can equal keeps the browser's own CORS decision. Not "null": opaque origins
    # (sandboxed frames, data: URLs) send exactly that.
    merged.setdefault(_ALLOW_ORIGIN, _NO_ORIGIN)
    return merged


@contextmanager
def refused_proxy_port() -> Iterator[int]:
    """A loopback port that is bound but never listens: every connection is refused."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((LOOPBACK_HOST, 0))
        yield int(sock.getsockname()[1])
    finally:
        sock.close()


def launch_options(proxy_port: int) -> dict[str, Any]:
    """Chromium options that leave the route handler as the only way out.

    Playwright keeps loopback on the proxy too (it adds ``<-loopback>``), and WebRTC is
    limited to proxied traffic so it cannot send UDP to an address of the page's choice.
    """
    return {
        "headless": True,
        "proxy": {"server": f"http://{LOOPBACK_HOST}:{proxy_port}"},
        "args": ["--force-webrtc-ip-handling-policy=disable_non_proxied_udp"],
    }


class _RequestGuard:
    """Check every HTTP request, including each redirect hop, and send it ourselves.

    Each request is answered from ``fetch_once``, so its socket goes only to an address
    that passed the SSRF check; Chromium's own network stack is never used. Redirects
    are returned to this handler: the main page follows them by navigating again, and
    anything else follows only same-origin redirects, since following one across
    origins from here would forward credentials and file the answer under the wrong
    origin.
    """

    def __init__(
        self,
        timeout_ms: int = DEFAULT_TIMEOUT_SECONDS * _MS_PER_SECOND,
        fetch: Fetcher = fetch_once,
    ) -> None:
        self._timeout_ms = timeout_ms
        self._fetch = fetch
        self._redirect: str | None = None
        self._main_frame: Any = None

    def _is_main_navigation(self, request: Any) -> bool:
        if not request.is_navigation_request():
            return False
        try:
            return request.frame is self._main_frame
        except Exception:  # a popup's first request has no frame yet
            return False

    def _send(self, request: Any, url: str) -> HopResponse | None:
        try:
            return self._fetch(
                url,
                context=_CONTEXT,
                method=request.method,
                headers=_forwarded_headers(request),
                data=request.post_data_buffer,
                timeout=self._timeout_ms / _MS_PER_SECOND,
            )
        except (SystemExit, URLError, HTTPException, OSError, ValueError) as exc:
            reason = str(exc).splitlines()[:1]
            print(f"playwright: request failed: {url!r}: {reason}", file=sys.stderr)
            return None

    def _fulfil(self, route: Any, hop: HopResponse) -> bool:
        try:
            body = _decoded_body(hop)
        except (ValueError, zlib.error) as exc:
            print(f"playwright: unreadable response: {exc}", file=sys.stderr)
            return False
        route.fulfill(status=hop.status, headers=_fulfil_headers(hop), body=body)
        return True

    def handle(self, route: Any) -> None:
        request = route.request
        url: str = request.url
        for _ in range(DEFAULT_MAX_REDIRECTS + 1):
            hop = self._send(request, url) if _is_allowed(url) else None
            if hop is None:
                break
            location = _header(hop, "location")
            if hop.status not in REDIRECT_STATUS_CODES or not location:
                if self._fulfil(route, hop):
                    return
                break
            if request.method not in ("GET", "HEAD"):
                break
            previous, url = url, urljoin(url, location)
            if not _is_allowed(url):  # also refuses a bad port before _origin parses it
                break
            if self._is_main_navigation(request):
                # Navigate again from outside so the page gets the right base URL.
                self._redirect = url
                route.fulfill(status=200, content_type="text/html", body="")
                return
            if _origin(url) != _origin(previous):
                print(f"playwright: not following cross-origin redirect {url!r}", file=sys.stderr)
                break
        route.abort()

    def navigate(self, page: Any, url: str) -> str:
        """Load ``url`` and return the address the page ended on."""
        self._main_frame = page.main_frame
        for _ in range(DEFAULT_MAX_REDIRECTS + 1):
            self._redirect = None
            try:
                page.goto(url, wait_until="domcontentloaded")
            except Exception as exc:
                raise SystemExit(f"{_CONTEXT}: could not load {url!r}: {exc}") from exc
            if self._redirect is None:
                final_url = page.url or url
                validate_public_http_url(final_url, context=f"{_CONTEXT} (final URL)")
                return final_url
            url = self._redirect
        raise SystemExit(f"{_CONTEXT}: too many redirects (max {DEFAULT_MAX_REDIRECTS})")

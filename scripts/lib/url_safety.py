"""HTTP(S) URL validation for ingest — block file:// and common SSRF targets."""

from __future__ import annotations

import ipaddress
import logging
import os
from dataclasses import dataclass
from email.message import Message
from http import HTTPStatus
from typing import Any, cast
from urllib.error import HTTPError
from urllib.parse import urljoin, urlparse
from urllib.request import (
    HTTPErrorProcessor,
    HTTPHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
)

from lib.http_defaults import DEFAULT_TIMEOUT_S, USER_AGENT
from lib.text_formats import HTTPS_SCHEME, TRUE_TEXT
from lib.url_safety_api import HTTPS_PORT, validate_https_api_host
from lib.url_safety_peer import (
    IPV4,
    SAFE_FETCH_ALLOW_MISSING_PEER_ENV,
    _assert_peer_allowed,
    _FetchResponse,
    _is_blocked_ssrf_ip,
    _is_non_public_ip,
    _peer_ip_from_response,
)
from lib.url_safety_pin import (
    PinnedHTTPHandler,
    PinnedHTTPSHandler,
    check_deadline,
    open_timeout,
    resolve_public_addresses,
    total_deadline,
)

__all__ = [
    "ALLOW_AMBIENT_PROXY_ENV",
    "DEFAULT_FETCH_TIMEOUT_S",
    "DEFAULT_MAX_BYTES",
    "DEFAULT_MAX_REDIRECTS",
    "DEFAULT_USER_AGENT",
    "HTTPS_PORT",
    "IPV4",
    "READ_BLOCK_BYTES",
    "REDIRECT_STATUS_CODES",
    "SAFE_FETCH_ALLOW_MISSING_PEER_ENV",
    "FetchOptions",
    "RequestOptions",
    "_assert_peer_allowed",
    "_is_blocked_ssrf_ip",
    "_is_non_public_ip",
    "_peer_ip_from_response",
    "build_safe_opener",
    "safe_fetch",
    "safe_request",
    "validate_https_api_host",
    "validate_public_http_url",
]

_log = logging.getLogger("llm_wiki.url_safety")

DEFAULT_FETCH_TIMEOUT_S = DEFAULT_TIMEOUT_S
DEFAULT_MAX_REDIRECTS = 5
DEFAULT_MAX_BYTES = 32 * 1024 * 1024
DEFAULT_USER_AGENT = USER_AGENT
READ_BLOCK_BYTES = 64 * 1024
REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})


def validate_public_http_url(url: str, *, context: str = "URL") -> str:
    """
    Ensure url is http(s) with a public (non-loopback/private) resolved address.

    Raises SystemExit on failure. Returns the original URL string on success.
    """
    url = url.strip()
    if not url:
        raise SystemExit(f"{context}: empty URL")

    parsed = urlparse(url)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", HTTPS_SCHEME):
        raise SystemExit(
            f"{context}: only http and https URLs are allowed (got scheme {scheme!r}; "
            "file:// and other schemes are blocked)."
        )

    host = parsed.hostname
    if not host:
        raise SystemExit(f"{context}: missing hostname in URL")
    try:
        port = parsed.port
    except ValueError:
        port = 0
    if port == 0:
        raise SystemExit(f"{context}: invalid port in URL {url!r}")

    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if _is_blocked_ssrf_ip(host):
            raise SystemExit(
                f"{context}: address {host!r} is not allowed (private/loopback/link-local)."
            )
        return url

    resolve_public_addresses(host, None, context)
    return url


class _NoRedirect(HTTPErrorProcessor):
    """Return 3xx responses to the caller instead of following them."""

    def http_response(self, request: Request, response: object) -> object:
        return response

    https_response = http_response


ALLOW_AMBIENT_PROXY_ENV = "LLM_WIKI_ALLOW_AMBIENT_PROXY"


def build_safe_opener() -> Any:
    """Opener carrying the outbound policy: no ambient proxy, no auto-redirect, and
    sockets that connect only to an address that passed the SSRF check.

    Proxying hands URL routing to another process, so ``HTTP(S)_PROXY`` is ignored by
    default. Operators who must egress through a corporate proxy can set
    ``LLM_WIKI_ALLOW_AMBIENT_PROXY=1``; the socket then goes to the proxy, so neither
    pinning nor the post-connect peer check covers the target.
    """
    if os.environ.get(ALLOW_AMBIENT_PROXY_ENV, "").strip().lower() in ("1", TRUE_TEXT, "yes"):
        return build_opener(HTTPHandler(), HTTPSHandler(), _NoRedirect())
    return build_opener(ProxyHandler({}), PinnedHTTPHandler(), PinnedHTTPSHandler(), _NoRedirect())


@dataclass(frozen=True)
class FetchOptions:
    """Keyword options accepted by ``safe_fetch``."""

    context: str = "URL"
    timeout: float = DEFAULT_FETCH_TIMEOUT_S
    max_redirects: int = DEFAULT_MAX_REDIRECTS
    max_bytes: int = DEFAULT_MAX_BYTES
    user_agent: str = DEFAULT_USER_AGENT
    headers: dict[str, str] | None = None


@dataclass(frozen=True)
class RequestOptions(FetchOptions):
    """Keyword options accepted by ``safe_request``."""

    method: str = "GET"
    data: bytes | None = None


def _check_limits(options: RequestOptions) -> None:
    if options.timeout <= 0:
        raise ValueError("safe_fetch timeout must be greater than zero")
    if options.max_redirects < 0:
        raise ValueError("safe_fetch max_redirects cannot be negative")
    if options.max_bytes <= 0:
        raise ValueError("safe_fetch max_bytes must be greater than zero")


def _follow_redirect(resp: _FetchResponse, current: str, hop: int, context: str) -> str:
    loc = resp.headers.get("Location")
    if not loc:
        raise SystemExit(f"{context}: redirect without Location")
    nxt = urljoin(current, loc)
    _log.info("safe_fetch redirect hop=%s from=%r to=%r", hop, current, nxt)
    return validate_public_http_url(nxt, context=f"{context} (redirect)")


def _follow_error_redirect(error: HTTPError, current: str, context: str) -> str:
    """Next URL for a redirect that urllib surfaced as an error."""
    loc = error.headers.get("Location") if error.headers else None
    if not loc:
        raise SystemExit(f"{context}: redirect without Location") from error
    nxt = urljoin(current, loc)
    return validate_public_http_url(nxt, context=f"{context} (redirect)")


def _read_capped(resp: _FetchResponse, max_bytes: int, context: str) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        block = resp.read(READ_BLOCK_BYTES)
        # A body cut short by the deadline must not pass for a complete one.
        check_deadline(context)
        if not block:
            break
        total += len(block)
        if total > max_bytes:
            raise SystemExit(f"{context}: response exceeds max_bytes={max_bytes}")
        chunks.append(block)
    return b"".join(chunks)


#: Caller headers that may follow a redirect to another origin; the rest are credentials.
_CROSS_ORIGIN_HEADERS = frozenset({"user-agent", "accept", "accept-language"})


def _origin(url: str) -> tuple[str, str, int | None]:
    parts = urlparse(url)
    return (parts.scheme, (parts.hostname or "").lower(), parts.port)


def safe_request(url: str, **options: Any) -> tuple[bytes, str, str]:
    """
    Send ``url`` under the outbound policy, with SSRF checks on every hop.
    ``options`` are the ``RequestOptions`` fields.

    A non-GET never follows redirects: replaying a credentialed body to a new
    origin is exactly what the redirect re-validation exists to prevent.

    Does not follow redirects automatically: each Location is re-validated. Each socket
    connects only to an address its own lookup checked (DNS rebinding), and the peer
    address is checked again after connect. ``timeout`` bounds the whole call, redirects,
    headers and body included; running out raises TimeoutError.
    Returns ``(body_bytes, final_url, content_type)``.
    Raises SystemExit on policy violations; URLError/HTTPError may propagate.
    """
    opts = RequestOptions(**options)
    _check_limits(opts)
    max_redirects = opts.max_redirects if opts.method.upper() == "GET" else 0
    current = validate_public_http_url(url, context=opts.context)
    hdrs = {"User-Agent": opts.user_agent, **(opts.headers or {})}
    opener = build_safe_opener()
    with total_deadline(opts.timeout, opts.context):
        for hop in range(max_redirects + 1):
            previous = current
            current, result = _send_hop(opener, opts, current, hop, hdrs)
            if result is not None:
                return result
            if _origin(current) != _origin(previous):
                hdrs = {k: v for k, v in hdrs.items() if k.lower() in _CROSS_ORIGIN_HEADERS}
    raise SystemExit(f"{opts.context}: too many redirects (max {max_redirects})")


def _send_hop(
    opener: Any, opts: RequestOptions, current: str, hop: int, hdrs: dict[str, str]
) -> tuple[str, tuple[bytes, str, str] | None]:
    """One hop: ``(next_url, None)`` for a redirect, else ``(url, (body, url, type))``."""
    context = opts.context
    req = Request(current, headers=hdrs, data=opts.data, method=opts.method)
    try:
        with cast(_FetchResponse, opener.open(req, timeout=open_timeout(context))) as resp:
            _assert_peer_allowed(resp, context=context, url=current)
            status = resp.status or resp.getcode()
            if status in REDIRECT_STATUS_CODES:
                return _follow_redirect(resp, current, hop, context), None
            if status and int(status) >= HTTPStatus.BAD_REQUEST:
                headers = cast(Message, resp.headers)
                raise HTTPError(current, int(status), resp.reason, headers, None)
            body = _read_capped(resp, opts.max_bytes, context)
            return current, (body, current, resp.headers.get("Content-Type", "") or "")
    except HTTPError as e:
        if e.code not in REDIRECT_STATUS_CODES:
            raise
        return _follow_error_redirect(e, current, context), None


def safe_fetch(url: str, **options: Any) -> tuple[bytes, str, str]:
    """GET ``url`` under the outbound policy. See :func:`safe_request`.

    ``options`` are the ``FetchOptions`` fields.
    """
    FetchOptions(**options)
    return safe_request(url, method="GET", **options)

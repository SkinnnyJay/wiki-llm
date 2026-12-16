"""HTTP(S) URL validation for ingest — block file:// and common SSRF targets."""

from __future__ import annotations

import ipaddress
import logging
import os
import socket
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


def _check_resolved_addresses(host: str, context: str) -> None:
    """Fail unless ``host`` resolves and every address it resolves to is public."""
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise SystemExit(f"{context}: could not resolve host {host!r}: {e}") from e

    seen: set[str] = set()
    for info in infos:
        sockaddr = info[4]
        ip_str = str(sockaddr[0])
        if ip_str in seen:
            continue
        seen.add(ip_str)
        if _is_blocked_ssrf_ip(ip_str):
            raise SystemExit(
                f"{context}: host {host!r} resolves to {ip_str}, which is not allowed "
                "(private network, loopback, link-local, or cloud metadata)."
            )

    if not seen:
        raise SystemExit(f"{context}: no addresses resolved for {host!r}")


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
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if _is_blocked_ssrf_ip(host):
            raise SystemExit(
                f"{context}: address {host!r} is not allowed (private/loopback/link-local)."
            )
        return url

    _check_resolved_addresses(host, context)
    return url


class _NoRedirect(HTTPErrorProcessor):
    """Return 3xx responses to the caller instead of following them."""

    def http_response(self, request: Request, response: object) -> object:
        return response

    https_response = http_response


ALLOW_AMBIENT_PROXY_ENV = "LLM_WIKI_ALLOW_AMBIENT_PROXY"


def build_safe_opener() -> Any:
    """Opener carrying the outbound policy: no ambient proxy, no auto-redirect.

    Proxying hands URL routing to another process and defeats the post-connect
    peer verification, so ``HTTP(S)_PROXY`` is ignored by default. Operators who
    must egress through a corporate proxy can set
    ``LLM_WIKI_ALLOW_AMBIENT_PROXY=1``; peer verification is then best-effort.
    """
    handlers: list[Any] = []
    if os.environ.get(ALLOW_AMBIENT_PROXY_ENV, "").strip().lower() not in (
        "1",
        TRUE_TEXT,
        "yes",
    ):
        handlers.append(ProxyHandler({}))
    handlers += [HTTPHandler(), HTTPSHandler(), _NoRedirect()]
    return build_opener(*handlers)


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
        if not block:
            break
        total += len(block)
        if total > max_bytes:
            raise SystemExit(f"{context}: response exceeds max_bytes={max_bytes}")
        chunks.append(block)
    return b"".join(chunks)


def safe_request(url: str, **options: Any) -> tuple[bytes, str, str]:
    """
    Send ``url`` under the outbound policy, with SSRF checks on every hop.
    ``options`` are the ``RequestOptions`` fields.

    A non-GET never follows redirects: replaying a credentialed body to a new
    origin is exactly what the redirect re-validation exists to prevent.

    Does not follow redirects automatically: each Location is re-validated.
    After connect, re-checks the peer IP when available (DNS rebinding mitigation).
    Returns ``(body_bytes, final_url, content_type)``.
    Raises SystemExit on policy violations; URLError/HTTPError may propagate.
    """
    opts = RequestOptions(**options)
    _check_limits(opts)
    context = opts.context
    max_redirects = opts.max_redirects if opts.method.upper() == "GET" else 0

    current = validate_public_http_url(url, context=context)
    hdrs = {"User-Agent": opts.user_agent}
    if opts.headers:
        hdrs.update(opts.headers)

    opener = build_safe_opener()

    for hop in range(max_redirects + 1):
        req = Request(current, headers=hdrs, data=opts.data, method=opts.method)
        try:
            with cast(_FetchResponse, opener.open(req, timeout=opts.timeout)) as resp:
                _assert_peer_allowed(resp, context=context, url=current)
                status = resp.status or resp.getcode()
                if status in REDIRECT_STATUS_CODES:
                    current = _follow_redirect(resp, current, hop, context)
                    continue
                if status and int(status) >= HTTPStatus.BAD_REQUEST:
                    raise HTTPError(
                        current,
                        int(status),
                        resp.reason,
                        cast(Message, resp.headers),
                        None,
                    )
                body = _read_capped(resp, opts.max_bytes, context)
                ct = resp.headers.get("Content-Type", "") or ""
                return body, current, ct
        except HTTPError as e:
            if e.code not in REDIRECT_STATUS_CODES:
                raise
            current = _follow_error_redirect(e, current, context)

    raise SystemExit(f"{context}: too many redirects (max {max_redirects})")


def safe_fetch(url: str, **options: Any) -> tuple[bytes, str, str]:
    """GET ``url`` under the outbound policy. See :func:`safe_request`.

    ``options`` are the ``FetchOptions`` fields.
    """
    FetchOptions(**options)
    return safe_request(url, method="GET", **options)

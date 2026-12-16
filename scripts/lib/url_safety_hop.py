"""One request under the outbound policy, returned as is: no redirects, any status.

For callers that follow redirects themselves (the Playwright guard) but still need the
socket pinned to a checked address, as ``safe_request`` does.
"""

from __future__ import annotations

from dataclasses import dataclass
from email.message import Message
from typing import Any, cast
from urllib.request import Request

from lib.url_safety import (
    RequestOptions,
    _check_limits,
    _read_capped,
    build_safe_opener,
    validate_public_http_url,
)
from lib.url_safety_peer import _assert_peer_allowed, _FetchResponse
from lib.url_safety_pin import open_timeout, total_deadline


@dataclass(frozen=True)
class HopResponse:
    """Status, headers (repeats kept, in order) and body of one response."""

    status: int
    headers: list[tuple[str, str]]
    body: bytes


def fetch_once(url: str, **options: Any) -> HopResponse:
    """Send one request to ``url``; ``options`` are the ``RequestOptions`` fields.

    ``max_redirects`` is ignored: a 3xx comes back to the caller with its Location.
    ``timeout`` bounds the whole request, headers and body included (TimeoutError).
    Raises SystemExit on policy violations; URLError/OSError may propagate.
    """
    opts = RequestOptions(**options)
    _check_limits(opts)
    current = validate_public_http_url(url, context=opts.context)
    headers = {"User-Agent": opts.user_agent, **(opts.headers or {})}
    req = Request(current, headers=headers, data=opts.data, method=opts.method)
    opener = build_safe_opener()
    with (
        total_deadline(opts.timeout, opts.context),
        cast(_FetchResponse, opener.open(req, timeout=open_timeout(opts.context))) as resp,
    ):
        _assert_peer_allowed(resp, context=opts.context, url=current)
        status = int(resp.status or resp.getcode() or 0)
        items = cast(Message, resp.headers).items()
        body = _read_capped(resp, opts.max_bytes, opts.context)
    return HopResponse(status, [(str(k), str(v)) for k, v in items], body)

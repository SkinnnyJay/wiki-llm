"""Address classification and the post-connect peer check behind ``url_safety``."""

from __future__ import annotations

import ipaddress
import logging
import os
from typing import Protocol, runtime_checkable

from lib.text_formats import TRUE_TEXT

IPV4 = 4

_log = logging.getLogger("llm_wiki.url_safety")

SAFE_FETCH_ALLOW_MISSING_PEER_ENV = "LLM_WIKI_SAFE_FETCH_ALLOW_MISSING_PEER"


class _FetchHeaders(Protocol):
    """The small, stable subset of HTTP headers used by safe_fetch."""

    def get(self, name: str, default: str | None = None) -> str | None: ...


class _FetchResponse(Protocol):
    """Response contract returned by urllib after the dynamic transport boundary."""

    headers: _FetchHeaders
    status: int | None
    reason: str
    fp: object | None

    def __enter__(self) -> _FetchResponse: ...

    def __exit__(self, *args: object) -> None: ...

    def getcode(self) -> int | None: ...

    def read(self, amount: int = -1) -> bytes: ...


@runtime_checkable
class _HasRaw(Protocol):
    raw: object | None


@runtime_checkable
class _HasSocket(Protocol):
    _sock: object | None


@runtime_checkable
class _PeerSocket(Protocol):
    def getpeername(self) -> tuple[str, ...]: ...


def _is_non_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or getattr(ip, "is_reserved", False)
    )


def _is_blocked_ssrf_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    if ip.version == IPV4:
        if _is_non_public_ip(ip) or ip == ipaddress.IPv4Address("0.0.0.0"):
            return True
        return ip_str == "169.254.169.254"
    return _is_non_public_ip(ip) or getattr(ip, "is_unspecified", False)


def _peer_ip_from_response(resp: _FetchResponse) -> str | None:
    """Best-effort peer IP from an urllib response (post-connect SSRF check)."""
    fp = resp.fp
    if not isinstance(fp, _HasRaw | _HasSocket):
        return None
    raw = fp.raw if isinstance(fp, _HasRaw) else None
    sock = raw._sock if isinstance(raw, _HasSocket) else None
    if sock is None and isinstance(fp, _HasSocket):
        sock = fp._sock
    if not isinstance(sock, _PeerSocket):
        return None
    try:
        peer = sock.getpeername()
    except OSError:
        return None
    if not peer:
        return None
    return str(peer[0])


def _assert_peer_allowed(resp: _FetchResponse, *, context: str, url: str) -> None:
    peer = _peer_ip_from_response(resp)
    if peer is None:
        allow_missing = os.environ.get(SAFE_FETCH_ALLOW_MISSING_PEER_ENV, "").strip().lower() in (
            "1",
            TRUE_TEXT,
            "yes",
        )
        if allow_missing:
            _log.warning(
                "safe_fetch: could not read peer IP for %r (%s set)",
                url,
                SAFE_FETCH_ALLOW_MISSING_PEER_ENV,
            )
            return
        raise SystemExit(
            f"{context}: could not verify connected peer IP for {url!r} "
            f"(fail closed; set {SAFE_FETCH_ALLOW_MISSING_PEER_ENV}=1 only if required)"
        )
    if _is_blocked_ssrf_ip(peer):
        raise SystemExit(
            f"{context}: connected peer {peer!r} is not allowed "
            f"(private/loopback/link-local/metadata) for {url!r}"
        )

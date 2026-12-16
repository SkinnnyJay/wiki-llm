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
        not ip.is_global
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _networks(*cidrs: str) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    return tuple(ipaddress.ip_network(cidr) for cidr in cidrs)


# Same ranges as alexander-llm's TypeScript guard, so both block the same addresses.
_BLOCKED_V4 = _networks(
    "0.0.0.0/8",
    "10.0.0.0/8",
    "100.64.0.0/10",
    "127.0.0.0/8",
    "169.254.0.0/16",
    "172.16.0.0/12",
    "192.0.0.0/24",
    "192.0.2.0/24",
    "192.88.99.0/24",
    "192.168.0.0/16",
    "198.18.0.0/15",
    "198.51.100.0/24",
    "203.0.113.0/24",
    "224.0.0.0/4",
    "240.0.0.0/4",
)
# IPv6 is allow-listed: global unicast only, minus these, plus NAT64 of a public IPv4.
_GLOBAL_UNICAST = ipaddress.ip_network("2000::/3")
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_BLOCKED_V6 = _networks("2001::/23", "2001:db8::/32", "2002::/16", "3fff::/20")


def _is_blocked_v4(ip: ipaddress.IPv4Address) -> bool:
    return any(ip in net for net in _BLOCKED_V4) or _is_non_public_ip(ip)


def _is_blocked_v6(ip: ipaddress.IPv6Address) -> bool:
    if ip.ipv4_mapped is not None:
        return _is_blocked_v4(ip.ipv4_mapped)
    if ip in _NAT64:
        return _is_blocked_v4(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    if ip not in _GLOBAL_UNICAST or any(ip in net for net in _BLOCKED_V6):
        return True
    return _is_non_public_ip(ip)


def _is_blocked_ssrf_ip(ip_str: str) -> bool:
    """True for any address a fetch must not reach: everything but public unicast."""
    try:
        ip = ipaddress.ip_address(ip_str.split("%", 1)[0])
    except ValueError:
        return True
    if isinstance(ip, ipaddress.IPv4Address):
        return _is_blocked_v4(ip)
    return _is_blocked_v6(ip)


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

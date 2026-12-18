"""Refuse to serve MCP over HTTP with an unsafe host and token combination."""

from __future__ import annotations

import ipaddress
import sys
from typing import Any
from urllib.parse import urlsplit

from lib import choices

LOOPBACK_NAMES = ("localhost", "::1", "127.0.0.1")
LOOPBACK_HOST = LOOPBACK_NAMES[-1]


def is_loopback_host(host: str) -> bool:
    """True when `host` names the local machine."""
    hl = (host or "").strip().lower()
    if hl in LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def is_loopback_origin(header: str) -> bool:
    """True when a Host or Origin header value names the local machine."""
    value = header.strip()
    if "//" not in value:
        value = f"//{value}"
    try:
        hostname = urlsplit(value).hostname
    except ValueError:
        return False
    return is_loopback_host(hostname or "")


def _refuse(message: str) -> None:
    print(message, file=sys.stderr)
    sys.exit(1)


def require_safe_binding(mcp_cfg: dict[str, Any], host: str, host_is_loopback: bool) -> str:
    """Exit on an unsafe configuration; otherwise return the auth token (may be empty)."""
    require_lo = bool(mcp_cfg.get("sse_require_loopback", True))
    if require_lo and not host_is_loopback:
        _refuse(
            f"mcp.sse_require_loopback is true but host {host!r} is not loopback. "
            "Set mcp.sse_require_loopback to false only with firewall/TLS/proxy."
        )

    auth_token = str(mcp_cfg.get("sse_token") or "").strip()
    allow_empty = bool(mcp_cfg.get("sse_allow_empty_token", False))
    if not auth_token and not allow_empty and not host_is_loopback:
        _refuse(
            "mcp.sse_token is empty but host is not loopback. "
            "Set mcp.sse_token, bind to 127.0.0.1, or set mcp.sse_allow_empty_token=true "
            "(insecure)."
        )
    if not auth_token and host_is_loopback and not allow_empty:
        _require_read_only(mcp_cfg)
    return auth_token


def _require_read_only(mcp_cfg: dict[str, Any]) -> None:
    """A tokenless loopback server is only allowed when it cannot write."""
    tools_mode = str(mcp_cfg.get("tools_mode") or choices.FULL).strip().lower()
    if tools_mode not in ("read_only", "readonly"):
        _refuse(
            "error: mcp.sse_token is empty while tools_mode allows writes. "
            "Set mcp.sse_token, set mcp.tools_mode=read_only, or set "
            "mcp.sse_allow_empty_token=true (insecure)."
        )
    print(
        "warning: mcp.sse_token is empty; HTTP MCP on loopback has no auth (tools_mode=read_only).",
        file=sys.stderr,
    )

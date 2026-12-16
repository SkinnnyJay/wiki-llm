"""Allowlisted https origins for credentialed integration APIs."""

from __future__ import annotations

from urllib.parse import urlparse

from lib.text_formats import HTTPS_PREFIX, HTTPS_SCHEME

HTTPS_PORT = 443


def validate_https_api_host(
    configured: str | None,
    *,
    default_host: str,
    allowed_hosts: frozenset[str],
    integration_name: str,
) -> str:
    """
    Resolve integrations.*.api_base_url to an https origin using an allowlisted hostname.

    Raises SystemExit if the configured host is not allowed (prevents API key exfiltration).
    """
    if not configured or not str(configured).strip():
        return f"{HTTPS_PREFIX}{default_host}"

    raw = str(configured).strip().rstrip("/")
    parsed = urlparse(raw if "://" in raw else f"{HTTPS_PREFIX}{raw}")
    scheme = (parsed.scheme or HTTPS_SCHEME).lower()
    if scheme != HTTPS_SCHEME:
        raise SystemExit(f"{integration_name}: api_base_url must use https (got {scheme!r}).")
    host = (parsed.hostname or "").lower()
    if not host:
        raise SystemExit(f"{integration_name}: api_base_url has no hostname.")
    if host not in allowed_hosts:
        raise SystemExit(
            f"{integration_name}: api_base_url host {host!r} is not allowed. "
            f"Use one of: {', '.join(sorted(allowed_hosts))}."
        )
    try:
        port = parsed.port
    except ValueError as exc:
        raise SystemExit(f"{integration_name}: api_base_url has an invalid port.") from exc
    if port and port != HTTPS_PORT:
        return f"{HTTPS_PREFIX}{host}:{port}"
    return f"{HTTPS_PREFIX}{host}"

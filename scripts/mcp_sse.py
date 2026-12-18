#!/usr/bin/env python3
"""
HTTP JSON-RPC bridge for MCP (started with: llm-wiki mcp --transport sse).

The --transport sse flag name is a legacy convention; the actual protocol is
synchronous HTTP POST with JSON-RPC request/response (not Server-Sent Events).

Uses stdlib only. Clients POST a single JSON-RPC object; the response is returned
as application/json.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from mcp_protocol.http_handler import (
    _MAX_HTTP_JSON_BYTES as _MAX_HTTP_JSON_BYTES,
)
from mcp_protocol.http_handler import (
    Bridge,
    bound_handler,
)
from mcp_protocol.http_policy import LOOPBACK_HOST as LOOPBACK_HOST
from mcp_protocol.http_policy import is_loopback_host, require_safe_binding
from mcp_protocol.http_server import (
    MCP_HTTP_CLIENT_TIMEOUT_SECONDS as MCP_HTTP_CLIENT_TIMEOUT_SECONDS,
)
from mcp_protocol.http_server import (
    MCP_HTTP_MAX_WORKERS as MCP_HTTP_MAX_WORKERS,
)
from mcp_protocol.http_server import (
    BoundedMCPHTTPServer,
)
from script_common import VAULT_ENV


def run_sse_server(
    vault: Path,
    port: int,
    host: str = LOOPBACK_HOST,
) -> None:
    """Listen for POST / and POST /mcp with JSON-RPC bodies; print URL on stderr."""
    os.environ[VAULT_ENV] = str(vault.resolve())

    from lib.config_loader import load_config

    cfg = load_config(vault)
    auth_token = require_safe_binding(cfg.get("mcp") or {}, host, is_loopback_host(host))

    from mcp import server as mcp_server

    if not mcp_server.initialize(vault, require_enabled=True):
        print("MCP is disabled in config.json.", file=sys.stderr)
        raise SystemExit(1)
    logger = mcp_server.get_logger()

    local_only = not auth_token and is_loopback_host(host)
    handler = bound_handler(Bridge(auth_token, mcp_server, local_only=local_only))
    httpd = BoundedMCPHTTPServer((host, port), handler)
    logger.info("llm-wiki MCP HTTP listening on http://%s:%s/ (POST JSON-RPC)", host, port)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()

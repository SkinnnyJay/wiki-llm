"""Line-delimited JSON-RPC loop over stdin and stdout."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from typing import Any

from mcp_protocol.logs import _mcp_log_extra, _mcp_log_line, logger

Handler = Callable[[dict[str, Any]], "dict[str, Any] | None"]


def _parse_line(line: str, max_bytes: int) -> dict[str, Any] | None:
    """The request on one stdin line, or None for lines that are skipped."""
    if len(line) > max_bytes:
        logger.error(
            _mcp_log_line("mcp stdin line too large", max_bytes=max_bytes, line_bytes=len(line)),
            extra=_mcp_log_extra(),
        )
        return None
    line = line.strip()
    if not line:
        return None
    parsed = json.loads(line)
    return parsed if isinstance(parsed, dict) else None


def serve_stdio(handle_request: Handler, max_line_bytes: int) -> None:
    while True:
        request: dict[str, Any] | None = None
        try:
            line = sys.stdin.readline()
            if not line:
                break
            request = _parse_line(line, max_line_bytes)
            if request is None:
                continue
            response = handle_request(request)
            if response is not None:
                sys.stdout.write(json.dumps(response) + "\n")
                sys.stdout.flush()
        except KeyboardInterrupt:
            break
        except json.JSONDecodeError as e:
            logger.error("Invalid JSON: %s", e)
        except Exception:
            logger.exception(
                _mcp_log_line("mcp request failed", request_id=(request or {}).get("id")),
                extra=_mcp_log_extra(request_id=(request or {}).get("id")),
            )

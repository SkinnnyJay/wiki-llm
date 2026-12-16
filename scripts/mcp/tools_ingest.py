"""MCP ingest tool handler."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ingest.base import IngestResult
from ingest.constants import OUT_FLAG

from mcp.ctx import get_cfg, mcp_cfg, no_vault, require_vault, vault_ok
from mcp.params import split_csv, spread_params


@dataclass
class IngestParams:
    adapter: str
    source: str
    tags: str = ""
    out: str = ""
    force: bool = False
    force_security: bool = False


def _policy_refusal(force_security: bool) -> dict[str, Any] | None:
    if not bool(mcp_cfg().get("ingest_enabled", False)):
        return {"skipped": True, "reason": "mcp.ingest_enabled is false"}
    if force_security and not bool(mcp_cfg().get("allow_force_security", False)):
        return {
            "success": False,
            "error": "force_security requires mcp.allow_force_security=true",
        }
    return None


def _adapter_refusal(adapter: str) -> dict[str, Any] | None:
    from ingest.registry import LOCAL_PATH_ADAPTER_IDS, adapter_map

    if adapter in LOCAL_PATH_ADAPTER_IDS and not bool(
        mcp_cfg().get("allow_local_file_ingest", False)
    ):
        return {
            "success": False,
            "error": (
                f"adapter={adapter!r} reads a local host path; set "
                "mcp.allow_local_file_ingest=true to enable over MCP "
                "(CLI ingest remains unrestricted)"
            ),
        }

    adapters = adapter_map()
    if adapter not in adapters:
        return {
            "error": f"Unknown adapter: {adapter}",
            "available": list(adapters.keys()),
        }
    return None


def _finish_ingest(
    vault: Path, params: IngestParams, result: IngestResult, post_ingest: Callable[..., int]
) -> dict[str, Any]:
    """Run the post-ingest pipeline on what the adapter wrote."""
    try:
        exit_code = post_ingest(
            vault,
            get_cfg(),
            result.output_path,
            force=params.force,
            force_security=params.force_security,
            commit_body=result.commit_body,
            manual_tags=split_csv(params.tags),
        )
    except Exception as e:
        return {
            "success": False,
            "adapter": params.adapter,
            "ingest_message": result.message,
            "error": str(e),
        }
    return {
        "success": exit_code == 0,
        "adapter": params.adapter,
        "result": result.message,
        "post_ingest_exit_code": exit_code,
    }


@spread_params(IngestParams)
def tool_wiki_ingest(params: IngestParams) -> dict[str, Any]:
    """Trigger an ingest adapter and run the post-ingest pipeline (matches CLI ingest)."""
    if not vault_ok():
        return no_vault()
    vault = require_vault()
    refusal = _policy_refusal(params.force_security)
    if refusal is not None:
        return refusal
    from ingest.registry import run_ingest
    from lib.ingest_finish import post_ingest

    refusal = _adapter_refusal(params.adapter)
    if refusal is not None:
        return refusal
    argv = [params.source]
    if params.out:
        argv.extend([OUT_FLAG, params.out])
    try:
        result = run_ingest(vault, get_cfg(), params.adapter, argv, force_adapter=params.force)
    except SystemExit as e:
        msg = str(e) if str(e) else (str(e.code) if isinstance(e.code, int) else "ingest failed")
        return {"success": False, "error": msg}
    except Exception as e:
        return {"success": False, "error": str(e)}
    return _finish_ingest(vault, params, result, post_ingest)

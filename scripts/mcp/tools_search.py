"""MCP search tool handlers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ingest.constants import UNKNOWN, WIKI_DIR

from mcp.constants import BACKEND_KEY
from mcp.ctx import get_search, no_vault, vault_ok
from mcp.params import spread_params


@dataclass
class SearchParams:
    query: str
    limit: int = 5
    tag: str = ""
    scope: str = WIKI_DIR
    wing: str = ""
    room: str = ""


@spread_params(SearchParams)
def tool_wiki_search(params: SearchParams) -> dict[str, Any]:
    """Search the vault. Default scope=wiki (compiled knowledge); use raw/all for evidence."""
    if not vault_ok():
        return no_vault()
    results = get_search().search(
        params.query,
        limit=params.limit,
        tag=params.tag or None,
        scope=params.scope,
        wing=params.wing or None,
        room=params.room or None,
    )
    return {
        "results": [r.to_dict() for r in results],
        "count": len(results),
        "backend": get_search().index_status().get(BACKEND_KEY, UNKNOWN),
    }


def tool_wiki_find_related(page_path: str, limit: int = 5) -> dict[str, Any]:
    """Find pages semantically similar to a given page."""
    if not vault_ok():
        return no_vault()
    results = get_search().find_related(page_path, limit=limit)
    return {"results": [r.to_dict() for r in results], "count": len(results)}


def tool_wiki_search_index_status() -> dict[str, Any]:
    """Show search index stats."""
    if not vault_ok():
        return no_vault()
    return get_search().index_status()

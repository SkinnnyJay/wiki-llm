"""Vault setup, ingest, raw, git, integrations, and related CLI commands."""

from __future__ import annotations

import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from cli.git_commands import cmd_git
from cli.ingest_commands import cmd_deps, cmd_ingest, cmd_security
from cli.integrations_commands import (
    TOKEN_VISIBLE_CHARS,
    _adapters_needing_keys,
    _integration_env,
    cmd_integrations,
)
from cli.quality_commands import (
    cmd_compile,
    cmd_diff,
    cmd_knowledge_test,
    cmd_lint,
    cmd_validate,
)
from cli.query_commands import cmd_list_topics, cmd_research_loop_cli, cmd_search, cmd_wakeup
from cli.raw_commands import cmd_raw_finish, cmd_raw_rebuild_index, cmd_raw_record, cmd_raw_validate
from cli.setup_commands import cmd_configure, cmd_setup, cmd_sync_agent_docs
from cli.site_commands import cmd_build_site, cmd_graph, cmd_graph_knowledge
from cli.teardown_commands import cmd_teardown
from cli.viewer_service import (
    LEGACY_VIEWER_PID_NAME,
    VIEWER_IDENTITY_NAME,
    VIEWER_KIND,
    cmd_stop_viewer_http,
)

__all__ = [
    "LEGACY_VIEWER_PID_NAME",
    "TOKEN_VISIBLE_CHARS",
    "VIEWER_IDENTITY_NAME",
    "VIEWER_KIND",
    "_adapters_needing_keys",
    "_integration_env",
    "cmd_build_site",
    "cmd_compile",
    "cmd_configure",
    "cmd_deps",
    "cmd_diff",
    "cmd_git",
    "cmd_graph",
    "cmd_graph_knowledge",
    "cmd_ingest",
    "cmd_integrations",
    "cmd_knowledge_test",
    "cmd_lint",
    "cmd_list_topics",
    "cmd_raw_finish",
    "cmd_raw_rebuild_index",
    "cmd_raw_record",
    "cmd_raw_validate",
    "cmd_research_loop_cli",
    "cmd_search",
    "cmd_security",
    "cmd_setup",
    "cmd_stop_viewer_http",
    "cmd_sync_agent_docs",
    "cmd_teardown",
    "cmd_validate",
    "cmd_wakeup",
]

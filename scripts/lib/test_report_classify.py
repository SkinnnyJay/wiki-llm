"""Decide which documented llm-wiki commands the report may execute."""

from __future__ import annotations

from lib.choices import (
    BRAVE,
    BUILD_SITE,
    DIFF,
    FILE,
    FLAG_DRY_RUN,
    FLAG_LIST,
    HACKERNEWS,
    INGEST,
    LIFECYCLE,
    NETWORK,
    PERPLEXITY,
    RESEARCH_LOOP_COMMAND,
    SCAN,
    SECURITY,
    SKIP,
    VALIDATE,
)
from lib.config_keys import INTEGRATIONS
from lib.fields import QUERY, STATUS

ARGV_WITH_SUBCOMMAND = 2

_NETWORK_ADAPTERS = ("url", HACKERNEWS, "youtube", "twitter", PERPLEXITY, BRAVE)

_GIT_NEEDS_HISTORY = (SKIP, "needs ≥1 git commit (fresh vault has none)")
_RUN = ("run", "")

_SUBCOMMAND_RULES: dict[tuple[str, str], tuple[str, str]] = {
    (INTEGRATIONS, VALIDATE): (SKIP, "exits 1 if any adapter lacks keys (expected in dev)"),
    (INTEGRATIONS, "wizard"): (SKIP, "interactive wizard"),
    (INTEGRATIONS, STATUS): _RUN,
    ("git", "log"): _GIT_NEEDS_HISTORY,
    ("git", LIFECYCLE): _GIT_NEEDS_HISTORY,
    ("git", QUERY): _GIT_NEEDS_HISTORY,
    ("git", STATUS): _RUN,
    ("git", DIFF): _RUN,
    (SECURITY, SCAN): (SKIP, "needs file path"),
}

_COMMAND_RULES: dict[str, tuple[str, str]] = {
    "deps": (SKIP, "optional PDF/Vision deps — run manually: llm-wiki deps check"),
    "validate": _RUN,
    "build-site": _RUN,
    "build-og": _RUN,
    "wake-up": _RUN,
    "list-topics": _RUN,
    "check": _RUN,
    "graph": _RUN,
    "graph-knowledge": _RUN,
    "raw": (SKIP, "raw subcommand handled in vault flow"),
    "setup": (SKIP, "setup handled in vault flow"),
}


def _classify_ingest(adapter: str, *, network: bool) -> tuple[str, str]:
    if adapter == FLAG_LIST:
        return _RUN
    if adapter == FILE:
        return "rewrite_file", ""
    if network:
        return _RUN
    if adapter in _NETWORK_ADAPTERS:
        return NETWORK, f"ingest {adapter} needs --network"
    return NETWORK, "ingest adapter may need network"


def _flag_skip_reason(argv: list[str]) -> str | None:
    """Why the command's flags rule out running it unattended, if they do."""
    a0 = argv[0]
    if a0 == RESEARCH_LOOP_COMMAND and FLAG_DRY_RUN not in argv:
        return "use research-loop --dry-run only in report"
    if a0 == "configure" and "-i" in argv:
        return "interactive configure"
    if a0 == "teardown" and "--purge" in argv:
        return "destructive teardown"
    if a0 in (BUILD_SITE, "build-og") and "--serve" in argv:
        return "foreground viewer server; stop manually with Ctrl+C"
    return None


def _classify_argv(argv: list[str], *, network: bool) -> tuple[str, str]:
    """
    Return (action, reason) where action is run|skip|network|rewrite_file.
    """
    if not argv:
        return SKIP, "empty argv"
    a0 = argv[0]
    sub = argv[1] if len(argv) >= ARGV_WITH_SUBCOMMAND else None
    if a0 == INGEST and sub is not None:
        return _classify_ingest(sub, network=network)
    reason = _flag_skip_reason(argv)
    if reason is not None:
        return SKIP, reason
    rule = _SUBCOMMAND_RULES.get((a0, sub or "")) or _COMMAND_RULES.get(a0)
    return rule or (SKIP, f"not allowlisted ({a0})")

"""Decide which documented llm-wiki commands the report may execute."""

from __future__ import annotations

ARGV_WITH_SUBCOMMAND = 2

_NETWORK_ADAPTERS = ("url", "hackernews", "youtube", "twitter", "perplexity", "brave")

_GIT_NEEDS_HISTORY = ("skip", "needs ≥1 git commit (fresh vault has none)")
_RUN = ("run", "")

_SUBCOMMAND_RULES: dict[tuple[str, str], tuple[str, str]] = {
    ("integrations", "validate"): ("skip", "exits 1 if any adapter lacks keys (expected in dev)"),
    ("integrations", "wizard"): ("skip", "interactive wizard"),
    ("integrations", "status"): _RUN,
    ("git", "log"): _GIT_NEEDS_HISTORY,
    ("git", "lifecycle"): _GIT_NEEDS_HISTORY,
    ("git", "query"): _GIT_NEEDS_HISTORY,
    ("git", "status"): _RUN,
    ("git", "diff"): _RUN,
    ("security", "scan"): ("skip", "needs file path"),
}

_COMMAND_RULES: dict[str, tuple[str, str]] = {
    "deps": ("skip", "optional PDF/Vision deps — run manually: llm-wiki deps check"),
    "validate": _RUN,
    "build-site": _RUN,
    "build-og": _RUN,
    "wake-up": _RUN,
    "list-topics": _RUN,
    "check": _RUN,
    "graph": _RUN,
    "graph-knowledge": _RUN,
    "raw": ("skip", "raw subcommand handled in vault flow"),
    "setup": ("skip", "setup handled in vault flow"),
}


def _classify_ingest(adapter: str, *, network: bool) -> tuple[str, str]:
    if adapter == "--list":
        return _RUN
    if adapter == "file":
        return "rewrite_file", ""
    if network:
        return _RUN
    if adapter in _NETWORK_ADAPTERS:
        return "network", f"ingest {adapter} needs --network"
    return "network", "ingest adapter may need network"


def _flag_skip_reason(argv: list[str]) -> str | None:
    """Why the command's flags rule out running it unattended, if they do."""
    a0 = argv[0]
    if a0 == "research-loop" and "--dry-run" not in argv:
        return "use research-loop --dry-run only in report"
    if a0 == "configure" and "-i" in argv:
        return "interactive configure"
    if a0 == "teardown" and "--purge" in argv:
        return "destructive teardown"
    if a0 in ("build-site", "build-og") and "--serve" in argv:
        return "foreground viewer server; stop manually with Ctrl+C"
    return None


def _classify_argv(argv: list[str], *, network: bool) -> tuple[str, str]:
    """
    Return (action, reason) where action is run|skip|network|rewrite_file.
    """
    if not argv:
        return "skip", "empty argv"
    a0 = argv[0]
    sub = argv[1] if len(argv) >= ARGV_WITH_SUBCOMMAND else None
    if a0 == "ingest" and sub is not None:
        return _classify_ingest(sub, network=network)
    reason = _flag_skip_reason(argv)
    if reason is not None:
        return "skip", reason
    rule = _SUBCOMMAND_RULES.get((a0, sub or "")) or _COMMAND_RULES.get(a0)
    return rule or ("skip", f"not allowlisted ({a0})")

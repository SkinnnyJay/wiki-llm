"""Which rerank backends can run here."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from benchmarks.keys import (
    CLAUDE_BINARY,
    CODEX_BINARY,
    INVOKE_ANTHROPIC_API,
    INVOKE_CLAUDE_CLI,
    INVOKE_CODEX_CLI,
    INVOKE_CUSTOM_CLI,
    INVOKE_OPENAI_API,
)

CLI_BINARIES = {INVOKE_CLAUDE_CLI: CLAUDE_BINARY, INVOKE_CODEX_CLI: CODEX_BINARY}
INVOKE_CROSS_ENCODER = "cross_encoder"


def _custom_cli_available(cli_argv: list[str] | None) -> bool:
    import shutil

    if not (isinstance(cli_argv, list) and cli_argv):
        return False
    return bool(shutil.which(str(cli_argv[0])) or Path(str(cli_argv[0])).is_file())


def rerank_backend_available(
    invoke: str, *, api_key: str = "", cli_argv: list[str] | None = None
) -> bool:
    """Can this rerank backend actually run here?

    CLI backends are checked with `shutil.which` even when `invoke` is explicit,
    so a missing binary is reported as unavailable instead of counted as an LLM run.
    """
    import shutil

    invoke = (invoke or "").strip().lower()
    if invoke in CLI_BINARIES:
        return bool(shutil.which(CLI_BINARIES[invoke]))
    if invoke == INVOKE_CUSTOM_CLI:
        return _custom_cli_available(cli_argv)
    if invoke in (INVOKE_ANTHROPIC_API, INVOKE_OPENAI_API):
        return bool(api_key)
    if invoke == INVOKE_CROSS_ENCODER:
        import importlib.util

        return importlib.util.find_spec("sentence_transformers") is not None
    return False


def _resolve_auto_invoke(api_key: str) -> str | None:
    """Pick the best available rerank backend: CLIs first (free), then APIs."""
    import shutil

    for invoke, binary in CLI_BINARIES.items():
        if shutil.which(binary):
            return invoke
    if api_key:
        return INVOKE_ANTHROPIC_API
    if os.environ.get("OPENAI_API_KEY", ""):
        return INVOKE_OPENAI_API
    print("[rerank] auto: no CLI or API key found — skipping rerank", file=sys.stderr)
    return None

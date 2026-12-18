"""`llm-wiki setup`, `configure` and `sync-agent-docs`."""

from __future__ import annotations

import argparse
import contextlib
import shutil
import sys
from pathlib import Path

from lib import config_keys
from lib import git as vgit
from lib.config_loader import load_config, save_config
from lib.paths import plugin_root, resolve_vault

from cli import defaults, keys, words
from cli.arguments import ConfigureArgs, SetupArgs
from cli.config_edits import set_enabled
from cli.output import report_written
from cli.setup_wizard import _setup_wizard


def cmd_sync_agent_docs(args: argparse.Namespace) -> int:
    """Regenerate AGENTS.md / rules from docs/AGENTS.shared.md (plugin repo only)."""
    from lib.agent_docs import sync_agent_docs, verify_agent_docs

    root = plugin_root()
    if getattr(args, words.CHECK, False):
        return verify_agent_docs(root)
    return sync_agent_docs(root)


def cmd_configure(args: argparse.Namespace) -> int:
    options = ConfigureArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    if options.wiki_root:
        cfg[config_keys.WIKI_ROOT] = options.wiki_root
    if options.og_base_url is not None:
        cfg.setdefault(keys.VIEWER, {})[keys.OG_BASE_URL] = options.og_base_url
    if options.persona_name is not None:
        cfg.setdefault(keys.PERSONA, {})[keys.NAME] = options.persona_name
    for key, enabled in (
        (keys.VIEWER, options.viewer_enabled),
        ("git", options.git_enabled),
        (keys.RESEARCH_LOOP, options.research_enabled),
        (keys.INGESTION_SECURITY, options.security_enabled),
    ):
        if enabled is not None:
            set_enabled(cfg, key, enabled)
    save_config(vault, cfg)
    report_written(vault / defaults.CONFIG_FILE)
    return 0


def _report_missing_template(tpl: Path) -> None:
    print("Template missing:", tpl, file=sys.stderr)
    print(
        "Vault scaffolding needs a git clone or marketplace plugin install "
        "(templates/ is not shipped in the CLI/MCP wheel).",
        file=sys.stderr,
    )
    print(
        "See docs/INSTALL.md — use ./bin/llm-wiki setup from a full checkout.",
        file=sys.stderr,
    )


def cmd_setup(args: argparse.Namespace) -> int:
    options = SetupArgs.from_namespace(args)
    root = Path(options.root).resolve()
    vault = root / defaults.APP_NAME
    if options.vault:
        vault = Path(options.vault).resolve()
    tpl = plugin_root() / "templates" / defaults.APP_NAME
    if not tpl.is_dir():
        _report_missing_template(tpl)
        return 1
    shutil.copytree(tpl, vault, dirs_exist_ok=True)
    cfg = load_config(vault)

    if options.interactive or (sys.stdin.isatty() and not options.defaults):
        _setup_wizard(vault, cfg)
        cfg = load_config(vault)

    if cfg.get("git", {}).get("init_on_setup"):
        with contextlib.suppress(vgit.GitDisabledError):
            print(vgit.git_init(vault, cfg))
    print(f"Scaffolded vault at {vault}")
    print("\nNext: add hooks for automatic Memory Stack updates.")
    print(f"  See: {plugin_root() / 'hooks' / 'README.md'}")
    return 0

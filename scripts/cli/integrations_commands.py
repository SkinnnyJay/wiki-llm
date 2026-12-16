"""`llm-wiki integrations`: adapter readiness, API keys and the setup wizard."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from ingest.config import integration_config
from ingest.registry import adapter_map
from lib.config_loader import load_config, save_config
from lib.paths import resolve_vault

from cli import defaults, keys, words
from cli.arguments import IntegrationsArgs, required_text
from cli.claude_settings import _read_claude_settings, _set_integration_key, _settings_env
from cli.config_edits import set_enabled

TOKEN_VISIBLE_CHARS = 8
INDENT = "               "


def _integration_env(adapter_id: str) -> str | None:
    """Env var this adapter reads, or None when it needs no key."""
    cls = adapter_map().get(adapter_id)
    return cls.META.api_key_env if cls else None


def _integration_hint(adapter_id: str) -> str:
    cls = adapter_map().get(adapter_id)
    if not cls:
        return ""
    return cls.META.setup_hint or cls.META.notes


def _adapters_needing_keys() -> list[str]:
    return sorted(i for i, c in adapter_map().items() if c.META.api_key_env)


def _enable_adapter(cfg: dict[str, Any], adapter_id: str, enabled: bool) -> None:
    set_enabled(cfg.setdefault(keys.INTEGRATIONS, {}), adapter_id, enabled)


def _refuse_settings(exc: ValueError) -> int:
    print(f"Refusing to replace Claude settings: {exc}", file=sys.stderr)
    return 1


def _status(cfg: dict[str, Any]) -> int:
    integrations = cfg.get(keys.INTEGRATIONS) or {}
    for cls in adapter_map().values():
        slice_ = integration_config(cfg, cls.id)
        en = slice_.get(keys.ENABLED, True) if cls.id in integrations else True
        warns = cls.setup_checks(slice_)
        w = "; ".join(warns) if warns else "ok"
        print(f"{cls.id:14} enabled={en!s:<5}  {w}")
    return 0


def _validate(cfg: dict[str, Any]) -> int:
    bad = False
    for cls in adapter_map().values():
        slice_ = integration_config(cfg, cls.id)
        for w in cls.setup_checks(slice_):
            print(f"{cls.id}: {w}")
            bad = True
    return 1 if bad else 0


def _set_key(vault: Path, cfg: dict[str, Any], options: IntegrationsArgs) -> int:
    adapter_id = required_text(options.adapter, keys.ADAPTER)
    key_value = required_text(options.key_value, keys.KEY_VALUE)
    if adapter_id not in adapter_map():
        print(
            f"Unknown adapter '{adapter_id}'. Known: {sorted(adapter_map())}",
            file=sys.stderr,
        )
        return 1
    env_var = _integration_env(adapter_id)
    if not env_var:
        print(
            f"Adapter '{adapter_id}' needs no API key. "
            f"Adapters that do: {_adapters_needing_keys()}",
            file=sys.stderr,
        )
        return 1
    try:
        _set_integration_key(env_var, key_value)
    except ValueError as exc:
        return _refuse_settings(exc)
    _enable_adapter(cfg, adapter_id, True)
    save_config(vault, cfg)
    print(
        f"Set {env_var} in ~/.claude/settings.json and enabled {adapter_id} "
        f"in {defaults.CONFIG_FILE}."
    )
    return 0


def _print_hint(adapter_id: str) -> None:
    hint = _integration_hint(adapter_id)
    if hint:
        print(f"{INDENT}{hint}")


def _prompt_for_key(env_var: str, settings_env: dict[str, object]) -> str:
    raw_setting = settings_env.get(env_var, "")
    cur_in_settings = raw_setting if isinstance(raw_setting, str) else ""
    masked = (
        f"{cur_in_settings[:TOKEN_VISIBLE_CHARS]}…"
        if len(cur_in_settings) > TOKEN_VISIBLE_CHARS
        else cur_in_settings
    )
    prompt = f"{INDENT}Enter {env_var}{' [' + masked + ']' if masked else ''} (blank to skip): "
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def _prompt_for_enabled(adapter_id: str, current: object) -> str:
    try:
        return (
            input(f"{INDENT}Enable {adapter_id}? (y/n) [{'y' if current else 'n'}]: ")
            .strip()
            .lower()
        )
    except EOFError:
        return ""


def _wizard_adapter(cfg: dict[str, Any], cls: Any, settings_env: dict[str, object]) -> bool | None:
    """Walk one adapter; true when cfg changed, None when a key could not be saved."""
    from lib.emit import fail_mark, ok_mark

    slice_ = integration_config(cfg, cls.id)
    warns = cls.setup_checks(slice_)
    status = f"{ok_mark()} ok" if not warns else f"{fail_mark()} " + warns[0]
    env_var = _integration_env(cls.id) or ""
    print(f"  {cls.id:14}  {status}")
    if not warns:
        answer = _prompt_for_enabled(cls.id, slice_.get(keys.ENABLED, True))
        if answer not in ("y", "n"):
            return False
        _enable_adapter(cfg, cls.id, answer == "y")
        return True
    _print_hint(cls.id)
    if not env_var:
        return False
    val = _prompt_for_key(env_var, settings_env)
    if not val:
        return False
    try:
        _set_integration_key(env_var, val)
    except ValueError as exc:
        _refuse_settings(exc)
        return None
    _enable_adapter(cfg, cls.id, True)
    print(f"{INDENT}{ok_mark()} Saved to ~/.claude/settings.json")
    return True


def _wizard(vault: Path, cfg: dict[str, Any]) -> int:
    print("╔═══════════════════════════════════════════════════════╗")
    print("║         llm-wiki  Integrations Setup Wizard           ║")
    print("╚═══════════════════════════════════════════════════════╝")
    print()
    changed = False

    try:
        settings_env = _settings_env(_read_claude_settings())
    except ValueError as exc:
        return _refuse_settings(exc)

    for cls in sorted(adapter_map().values(), key=lambda c: c.id):
        outcome = _wizard_adapter(cfg, cls, settings_env)
        if outcome is None:
            return 1
        changed = changed or outcome
        print()
    if changed:
        save_config(vault, cfg)
        print(f"{defaults.CONFIG_FILE} updated.")
    print("Next: llm-wiki integrations validate  →  llm-wiki ingest <adapter> <url>")
    return 0


def cmd_integrations(args: argparse.Namespace) -> int:
    options = IntegrationsArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    sub = options.command

    if sub == words.STATUS:
        return _status(cfg)
    if sub == words.VALIDATE:
        return _validate(cfg)
    if sub == words.SET_KEY:
        return _set_key(vault, cfg, options)
    if sub == words.WIZARD:
        return _wizard(vault, cfg)

    print("Use: llm-wiki integrations status|validate|wizard|set-key <adapter> <key>")
    return 0

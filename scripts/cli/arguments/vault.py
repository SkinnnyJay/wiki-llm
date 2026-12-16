"""Arguments for vault setup, configuration and teardown."""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from cli import keys
from cli.arguments.readers import _optional_bool, _optional_text, _required_bool, _required_text


@dataclass(frozen=True)
class SetupArgs:
    root: str
    vault: str | None
    interactive: bool
    defaults: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> SetupArgs:
        return cls(
            root=_required_text(args, "root"),
            vault=_optional_text(args, "setup_vault") or _optional_text(args, keys.VAULT),
            interactive=_required_bool(args, "interactive"),
            defaults=_required_bool(args, "defaults"),
        )


@dataclass(frozen=True)
class TeardownArgs:
    vault: str | None
    dry_run: bool
    purge: bool
    artifacts: bool
    yes: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> TeardownArgs:
        return cls(
            vault=_optional_text(args, keys.VAULT),
            dry_run=_required_bool(args, keys.DRY_RUN),
            purge=_required_bool(args, "purge"),
            artifacts=_required_bool(args, "artifacts"),
            yes=_required_bool(args, "yes"),
        )


@dataclass(frozen=True)
class ConfigureArgs:
    vault: str | None
    wiki_root: str | None
    og_base_url: str | None
    viewer_enabled: bool | None
    git_enabled: bool | None
    research_enabled: bool | None
    security_enabled: bool | None
    persona_name: str | None

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> ConfigureArgs:
        return cls(
            vault=_optional_text(args, keys.VAULT),
            wiki_root=_optional_text(args, "wiki_root"),
            og_base_url=_optional_text(args, keys.OG_BASE_URL),
            viewer_enabled=_optional_bool(args, "viewer_enabled"),
            git_enabled=_optional_bool(args, "git_enabled"),
            research_enabled=_optional_bool(args, "research_enabled"),
            security_enabled=_optional_bool(args, "security_enabled"),
            persona_name=_optional_text(args, "persona_name"),
        )


@dataclass(frozen=True)
class VaultArgs:
    vault: str | None

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> VaultArgs:
        return cls(vault=_optional_text(args, keys.VAULT))


@dataclass(frozen=True)
class WakeupArgs:
    vault: str | None
    update_claude: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> WakeupArgs:
        return cls(
            vault=_optional_text(args, keys.VAULT),
            update_claude=_optional_bool(args, "update_claude") or False,
        )

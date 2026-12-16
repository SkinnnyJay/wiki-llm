"""Arguments for ingest, integrations, research, search and security."""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from cli import keys, words
from cli.arguments.choices import (
    INTEGRATIONS_COMMANDS,
    SEARCH_SCOPES,
    IntegrationsCommand,
    SearchScope,
)
from cli.arguments.readers import (
    _optional_bool,
    _optional_text,
    _optional_text_list,
    _positive_int,
    _required_text,
)


@dataclass(frozen=True)
class IngestArgs:
    vault: str | None
    list_adapters: bool
    force: bool
    force_security: bool
    tags: str
    adapter_args: list[str]

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> IngestArgs:
        raw_tags = _optional_text(args, keys.TAGS)
        adapter_args = _optional_text_list(args, "adapter_args")
        return cls(
            vault=_optional_text(args, keys.VAULT),
            list_adapters=_optional_bool(args, words.LIST) or False,
            force=_optional_bool(args, keys.FORCE) or False,
            force_security=_optional_bool(args, "force_security") or False,
            tags=raw_tags or "",
            adapter_args=adapter_args or [],
        )


@dataclass(frozen=True)
class IntegrationsArgs:
    vault: str | None
    command: IntegrationsCommand
    adapter: str | None
    key_value: str | None

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> IntegrationsArgs:
        command = _required_text(args, "integrations_cmd")
        if command not in INTEGRATIONS_COMMANDS:
            raise ValueError(f"integrations_cmd must be one of: {', '.join(INTEGRATIONS_COMMANDS)}")
        return cls(
            vault=_optional_text(args, keys.VAULT),
            command=command,
            adapter=_optional_text(args, keys.ADAPTER),
            key_value=_optional_text(args, keys.KEY_VALUE),
        )


@dataclass(frozen=True)
class ResearchLoopArgs:
    vault: str | None
    task: str | None
    dry_run: bool
    force: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> ResearchLoopArgs:
        return cls(
            vault=_optional_text(args, keys.VAULT),
            task=_optional_text(args, "task"),
            dry_run=_optional_bool(args, keys.DRY_RUN) or False,
            force=_optional_bool(args, keys.FORCE) or False,
        )


@dataclass(frozen=True)
class SecurityArgs:
    file: str

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> SecurityArgs:
        return cls(file=_required_text(args, keys.FILE))


@dataclass(frozen=True)
class SearchArgs:
    vault: str | None
    query: str
    limit: int
    tag: str | None
    scope: SearchScope

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> SearchArgs:
        scope = _required_text(args, "scope")
        if scope not in SEARCH_SCOPES:
            raise ValueError(f"scope must be one of: {', '.join(SEARCH_SCOPES)}")
        return cls(
            vault=_optional_text(args, keys.VAULT),
            query=_required_text(args, words.QUERY),
            limit=_positive_int(args, keys.LIMIT),
            tag=_optional_text(args, "tag") or None,
            scope=scope,
        )

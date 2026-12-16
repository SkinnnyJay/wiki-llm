"""Arguments for validation, lint, diff, compile and knowledge tests."""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from cli import keys
from cli.arguments.readers import _optional_bool, _optional_text


@dataclass(frozen=True)
class ValidateArgs:
    vault: str | None
    wikilinks: bool
    schema: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> ValidateArgs:
        return cls(
            vault=_optional_text(args, keys.VAULT),
            wikilinks=_optional_bool(args, "wikilinks") or False,
            schema=_optional_bool(args, keys.SCHEMA) or False,
        )


@dataclass(frozen=True)
class LintArgs:
    vault: str | None
    schema: bool
    no_stale: bool
    no_outputs: bool
    json_out: bool
    write_report: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> LintArgs:
        return cls(
            vault=_optional_text(args, keys.VAULT),
            schema=_optional_bool(args, keys.SCHEMA) or False,
            no_stale=_optional_bool(args, "no_stale") or False,
            no_outputs=_optional_bool(args, "no_outputs") or False,
            json_out=_optional_bool(args, keys.JSON_OUT) or False,
            write_report=_optional_bool(args, "write_report") or False,
        )


@dataclass(frozen=True)
class DiffArgs:
    vault: str | None
    since: str | None
    json_out: bool
    write_report: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> DiffArgs:
        return cls(
            vault=_optional_text(args, keys.VAULT),
            since=_optional_text(args, keys.SINCE),
            json_out=_optional_bool(args, keys.JSON_OUT) or False,
            write_report=_optional_bool(args, "write_report") or False,
        )


@dataclass(frozen=True)
class CompileArgs:
    vault: str | None
    schema: bool
    no_kg: bool
    no_site: bool
    raw: str | None
    stubs: bool
    json_out: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> CompileArgs:
        return cls(
            vault=_optional_text(args, keys.VAULT),
            schema=_optional_bool(args, keys.SCHEMA) or False,
            no_kg=_optional_bool(args, "no_kg") or False,
            no_site=_optional_bool(args, "no_site") or False,
            raw=_optional_text(args, "raw"),
            stubs=_optional_bool(args, "stubs") or False,
            json_out=_optional_bool(args, keys.JSON_OUT) or False,
        )


@dataclass(frozen=True)
class KnowledgeTestArgs:
    vault: str | None
    file: str | None
    json_out: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> KnowledgeTestArgs:
        return cls(
            vault=_optional_text(args, keys.VAULT),
            file=_optional_text(args, keys.FILE),
            json_out=_optional_bool(args, keys.JSON_OUT) or False,
        )

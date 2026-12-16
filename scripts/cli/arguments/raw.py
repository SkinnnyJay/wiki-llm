"""Arguments for the ``raw`` commands."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import cast

from cli import keys
from cli.arguments.choices import RAW_ACTIONS, RawAction
from cli.arguments.readers import _optional_bool, _optional_text, _required_text


def _optional_raw_action(args: argparse.Namespace, name: str) -> RawAction | None:
    action = _optional_text(args, name)
    if action is None:
        return None
    if action not in RAW_ACTIONS:
        raise ValueError(f"{name} must be one of: {', '.join(RAW_ACTIONS)}")
    return cast(RawAction, action)


@dataclass(frozen=True)
class RawValidateArgs:
    vault: str | None
    path: str
    autofix: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> RawValidateArgs:
        return cls(
            vault=_optional_text(args, keys.VAULT),
            path=_required_text(args, keys.PATH),
            autofix=_optional_bool(args, keys.AUTOFIX) or False,
        )


@dataclass(frozen=True)
class RawFinishArgs:
    vault: str | None
    path: str
    message: str
    goal: str | None
    record_action: RawAction | None
    notes: str | None
    autofix: bool
    skip_git: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> RawFinishArgs:
        autofix = _optional_bool(args, keys.AUTOFIX)
        return cls(
            vault=_optional_text(args, keys.VAULT),
            path=_required_text(args, keys.PATH),
            message=_required_text(args, keys.MESSAGE),
            goal=_optional_text(args, "goal"),
            record_action=_optional_raw_action(args, "record_action"),
            notes=_optional_text(args, keys.NOTES),
            autofix=True if autofix is None else autofix,
            skip_git=_optional_bool(args, "skip_git") or False,
        )


@dataclass(frozen=True)
class RawRecordArgs:
    vault: str | None
    path: str
    goal: str
    action: RawAction
    notes: str | None

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> RawRecordArgs:
        action = _optional_raw_action(args, "action")
        if action is None:
            raise ValueError("action must be provided")
        return cls(
            vault=_optional_text(args, keys.VAULT),
            path=_required_text(args, keys.PATH),
            goal=_required_text(args, "goal"),
            action=action,
            notes=_optional_text(args, keys.NOTES),
        )

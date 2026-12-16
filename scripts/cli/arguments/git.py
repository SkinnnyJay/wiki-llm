"""Arguments for the vault-scoped git command."""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from cli import keys
from cli.arguments.choices import GIT_COMMANDS, GitCommand
from cli.arguments.readers import _optional_bool, _optional_int, _optional_text, _required_text


@dataclass(frozen=True)
class GitArgs:
    vault: str | None
    command: GitCommand
    count: int | None
    since: str | None
    grep: str | None
    staged: bool
    message: str | None
    phase: str | None
    lifecycle_json: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> GitArgs:
        command = _required_text(args, "git_cmd")
        if command not in GIT_COMMANDS:
            raise ValueError(f"git_cmd must be one of: {', '.join(GIT_COMMANDS)}")
        return cls(
            vault=_optional_text(args, keys.VAULT),
            command=command,
            count=_optional_int(args, "n"),
            since=_optional_text(args, keys.SINCE),
            grep=_optional_text(args, keys.GREP),
            staged=_optional_bool(args, "staged") or False,
            message=_optional_text(args, keys.MESSAGE),
            phase=_optional_text(args, keys.PHASE),
            lifecycle_json=_optional_bool(args, "lifecycle_json") or False,
        )

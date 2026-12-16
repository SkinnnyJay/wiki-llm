"""`llm-wiki git`: vault-scoped git subcommands."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from lib import git as vgit
from lib.config_loader import load_config
from lib.paths import resolve_vault

from cli import defaults, keys, words
from cli.arguments import GitArgs

SUBJECT_CHARS = 100


def _init(vault: Path, cfg: dict[str, Any], _options: GitArgs) -> int:
    print(vgit.git_init(vault, cfg))
    return 0


def _status(vault: Path, cfg: dict[str, Any], _options: GitArgs) -> int:
    print(vgit.git_status(vault, cfg))
    return 0


def _log(vault: Path, cfg: dict[str, Any], options: GitArgs) -> int:
    print(
        vgit.git_log(
            vault,
            cfg,
            n=options.count or defaults.DEFAULT_LOG_COUNT,
            since=options.since,
            grep=options.grep,
        )
    )
    return 0


def _diff(vault: Path, cfg: dict[str, Any], options: GitArgs) -> int:
    print(vgit.git_diff(vault, cfg, staged=options.staged))
    return 0


def _snapshot(vault: Path, cfg: dict[str, Any], options: GitArgs) -> int:
    if not options.message:
        print("--message required", file=sys.stderr)
        return 1
    msg = options.message
    if options.phase:
        pfx = vgit.prefix_for_phase(cfg, options.phase)
        if not pfx:
            print(
                (
                    f"Unknown lifecycle phase {options.phase!r}. Configure "
                    f"git.lifecycle.phases in {defaults.CONFIG_FILE}."
                ),
                file=sys.stderr,
            )
            return 1
        msg = f"{pfx} {msg}"
    snap = vgit.git_snapshot(vault, cfg, msg)
    print(snap.message, file=sys.stdout if snap.ok else sys.stderr)
    return 0 if snap.ok else 1


def _lifecycle(vault: Path, cfg: dict[str, Any], options: GitArgs) -> int:
    rows = vgit.git_lifecycle_audit(
        vault,
        cfg,
        n=options.count or defaults.DEFAULT_LOG_COUNT,
        phase=options.phase,
        since=options.since,
    )
    if options.lifecycle_json:
        print(json.dumps(rows, indent=2))
        return 0
    print(f"{'date':<12} {keys.PHASE:<12} {keys.SUBJECT}")
    for r in rows:
        subj = (r.get(keys.SUBJECT) or "")[:SUBJECT_CHARS]
        print(f"{r.get('date', ''):<12} {r.get(keys.PHASE, ''):<12} {subj}")
    return 0


def _query(vault: Path, cfg: dict[str, Any], options: GitArgs) -> int:
    vgit.print_git_log_json(vault, cfg, n=options.count or defaults.DEFAULT_LOG_COUNT)
    return 0


_HANDLERS: dict[str, Callable[[Path, dict[str, Any], GitArgs], int]] = {
    words.INIT: _init,
    words.STATUS: _status,
    words.LOG: _log,
    words.DIFF: _diff,
    words.SNAPSHOT: _snapshot,
    words.LIFECYCLE: _lifecycle,
    words.QUERY: _query,
}


def cmd_git(args: argparse.Namespace) -> int:
    options = GitArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    handler = _HANDLERS.get(options.command)
    if handler is None:
        return 1
    try:
        return handler(vault, cfg, options)
    except vgit.GitDisabledError as e:
        print(e, file=sys.stderr)
        return 1

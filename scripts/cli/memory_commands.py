"""`llm-wiki memory`: session memory subcommands."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from lib import session_memory as mem
from lib.config_loader import load_config
from lib.paths import resolve_vault

from cli import defaults, keys
from cli.arguments import MemoryArgs

USAGE = "Usage: llm-wiki memory {save|log|list|show|recall|prune}"
DISABLED_NOTICE = "memory.enabled is false — skipping."
MAX_PREVIEW_FILE_BYTES = 4 * 1024 * 1024
DEFAULT_RECALL_LIMIT = 5
RECALL_SNIPPET_CHARS = 200


@dataclass(frozen=True)
class _MemoryContext:
    options: MemoryArgs
    vault: Path
    cfg: dict[str, Any]


def _resolve_session(ctx: _MemoryContext, explicit: str | None, *, label: str) -> str | None:
    """Session id, or None after printing why. `--current` wins over an explicit id."""
    current = ctx.options.current
    if not current and not explicit:
        print(f"{label}: pass --session-id or --current", file=sys.stderr)
        return None
    try:
        return mem.resolve_session_arg(ctx.vault, session_id=explicit, current=current)
    except (ValueError, FileNotFoundError) as exc:
        print(f"{label}: {exc}", file=sys.stderr)
        return None


def _read_preview_file(path_text: str) -> tuple[str | None, int | None]:
    p = Path(path_text).expanduser()
    if not p.is_file():
        print(f"memory log: not a file: {path_text}", file=sys.stderr)
        return None, 1
    try:
        raw = p.read_bytes()
    except OSError as e:
        print(f"memory log: {e}", file=sys.stderr)
        return None, 1
    if len(raw) > MAX_PREVIEW_FILE_BYTES:
        print("memory log: preview file exceeds 4 MiB — refusing", file=sys.stderr)
        return None, 1
    return raw.decode(defaults.ENCODING, errors=defaults.DECODE_ERRORS), None


def _resolve_message_preview_for_log(
    options: MemoryArgs,
) -> tuple[str | None, int | None]:
    """Return (preview, exit_code). exit_code is set on fatal read errors.

    Prefer ``--message-preview-file`` so hooks avoid shell-quoting issues with
    quotes, newlines, or box-drawing characters in assistant messages.
    """
    if options.message_preview_file:
        return _read_preview_file(options.message_preview_file)
    if options.message_preview is not None:
        return options.message_preview, None
    return os.environ.get("LLM_WIKI_MESSAGE_PREVIEW"), None


def _parse_metadata(raw: str | None) -> tuple[dict[str, object] | None, int | None]:
    if not raw:
        return None, None
    try:
        decoded = cast(object, json.loads(raw))
    except json.JSONDecodeError:
        print("Invalid JSON for --metadata", file=sys.stderr)
        return None, 1
    if not isinstance(decoded, dict):
        print("--metadata must be a JSON object", file=sys.stderr)
        return None, 1
    return cast(dict[str, object], decoded), None


def _split_tags(raw: str | None) -> list[str] | None:
    if not (raw or "").strip():
        return None
    return [t.strip() for t in (raw or "").split(",") if t.strip()]


def _save(ctx: _MemoryContext) -> int:
    if not mem.memory_enabled(ctx.cfg):
        print(DISABLED_NOTICE, file=sys.stderr)
        return 0
    options = ctx.options
    sid = _resolve_session(ctx, options.session_id, label="memory save")
    if sid is None:
        return 1
    meta, err = _parse_metadata(options.metadata)
    if err is not None:
        return err
    path = mem.memory_save(
        ctx.vault,
        ctx.cfg,
        sid,
        summary=options.summary,
        compact_summary=options.compact_summary,
        tags=_split_tags(options.tags),
        metadata=meta,
    )
    print(path.relative_to(ctx.vault))
    return 0


def _log(ctx: _MemoryContext) -> int:
    if not mem.memory_enabled(ctx.cfg):
        print(DISABLED_NOTICE, file=sys.stderr)
        return 0
    sid = _resolve_session(ctx, ctx.options.session_id, label="memory log")
    if sid is None:
        return 1
    preview, err = _resolve_message_preview_for_log(ctx.options)
    if err is not None:
        return err
    path = mem.memory_log_round(ctx.vault, ctx.cfg, sid, message_preview=preview)
    print(path.relative_to(ctx.vault))
    return 0


def _list(ctx: _MemoryContext) -> int:
    rows = mem.memory_list(
        ctx.vault,
        ctx.cfg,
        session_id=ctx.options.session_filter,
        tag=ctx.options.tag,
    )
    if ctx.options.json_out:
        print(json.dumps(rows, indent=2))
        return 0
    for r in rows:
        print(
            f"{r[keys.SESSION_ID]}\t{r.get('updated', '')}\trounds={r.get('rounds', 0)}\t"
            f"tags={','.join(r.get(keys.TAGS, []))}"
        )
    return 0


def _show(ctx: _MemoryContext) -> int:
    sid = _resolve_session(ctx, ctx.options.session_id_arg, label="memory show")
    if sid is None:
        return 1
    try:
        text = mem.memory_show(ctx.vault, ctx.cfg, sid)
    except FileNotFoundError:
        print(f"memory show: no memory for session: {sid}", file=sys.stderr)
        return 1
    if ctx.options.json_out:
        from lib.emit import emit_json

        emit_json({"session_id": sid, "content": text})
        return 0
    print(text, end="" if text.endswith("\n") else "\n")
    return 0


def _recall(ctx: _MemoryContext) -> int:
    options = ctx.options
    q = (options.query or "").strip()
    if not q:
        print("recall: query required", file=sys.stderr)
        return 1
    session_filter = options.session_filter
    if options.current:
        try:
            session_filter = mem.resolve_current_session(ctx.vault)
        except (ValueError, FileNotFoundError) as exc:
            print(f"memory recall: {exc}", file=sys.stderr)
            return 1
    results = mem.memory_recall(
        ctx.vault,
        ctx.cfg,
        q,
        session_id=session_filter,
        tag=options.tag,
        limit=options.limit or DEFAULT_RECALL_LIMIT,
    )
    if options.json_out:
        from lib.emit import emit_json

        emit_json({"results": [r.to_dict() for r in results], "count": len(results)})
        return 0
    for r in results:
        print(f"{r.path}\t{r.score}\t{r.snippet[:RECALL_SNIPPET_CHARS]}")
    return 0


def _prune(ctx: _MemoryContext) -> int:
    if not mem.memory_enabled(ctx.cfg):
        print(DISABLED_NOTICE, file=sys.stderr)
        return 0
    options = ctx.options
    try:
        out = mem.memory_prune(
            ctx.vault,
            ctx.cfg,
            session_id=options.session_filter,
            tag=options.tag,
            older_than_days=options.older_than,
            keep=options.keep,
            dry_run=options.dry_run,
        )
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    for d in out[keys.DELETED]:
        print(keys.DELETED if not out[keys.DRY_RUN] else "would delete", d)
    return 0


_HANDLERS: dict[str, Callable[[_MemoryContext], int]] = {
    "save": _save,
    "log": _log,
    "list": _list,
    "show": _show,
    "recall": _recall,
    "prune": _prune,
}


def cmd_memory(args: argparse.Namespace) -> int:
    options = MemoryArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    ctx = _MemoryContext(options, vault, load_config(vault))
    handler = _HANDLERS.get(options.command)
    if handler is None:
        print(USAGE, file=sys.stderr)
        return 1
    return handler(ctx)

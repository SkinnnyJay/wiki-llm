"""`llm-wiki metrics`: record, query and report vault metrics."""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from lib.config_loader import load_config
from lib.metrics import MetricsRecorder
from lib.paths import resolve_vault

from cli import defaults, keys
from cli.arguments import MetricsArgs, required_text

USAGE = "Usage: llm-wiki metrics {record|query|stats|clear|report|summary}"
DEFAULT_QUERY_LIMIT = 100
TIMESTAMP_CHARS = 19
UNKNOWN_FIELD = "?"


@dataclass(frozen=True)
class _MetricsContext:
    options: MetricsArgs
    vault: Path
    cfg: dict[str, Any]
    recorder: MetricsRecorder


def _coerce_value(raw: str) -> float | int | str:
    try:
        return int(raw)
    except ValueError:
        with contextlib.suppress(ValueError):
            return float(raw)
    return raw


def _parse_meta(raw: str | None) -> tuple[dict[str, object] | None, int | None]:
    if not raw:
        return None, None
    try:
        decoded = cast(object, json.loads(raw))
    except json.JSONDecodeError:
        print(f"Invalid JSON for --meta: {raw}", file=sys.stderr)
        return None, 1
    if not isinstance(decoded, dict):
        print("--meta must be a JSON object", file=sys.stderr)
        return None, 1
    return cast(dict[str, object], decoded), None


def _record(ctx: _MetricsContext) -> int:
    options = ctx.options
    key = required_text(options.key, "key")
    value = _coerce_value(required_text(options.value, keys.VALUE))
    meta, err = _parse_meta(options.meta)
    if err is not None:
        return err
    tags = [tag.strip() for tag in options.tags.split(",") if tag.strip()] if options.tags else None
    ctx.recorder.record(key, value, meta=meta, tags=tags)
    print(f"Recorded: {key}={value}")
    return 0


def _query(ctx: _MetricsContext) -> int:
    records = ctx.recorder.query(
        key=ctx.options.key,
        since=ctx.options.since,
        limit=ctx.options.limit or DEFAULT_QUERY_LIMIT,
    )
    if not records:
        print("No records found.")
        return 0
    if ctx.options.json_out:
        print(json.dumps(records, indent=2))
        return 0
    for rec in records:
        ts = rec.get("ts", UNKNOWN_FIELD)[:TIMESTAMP_CHARS]
        k = rec.get("key", UNKNOWN_FIELD)
        v = rec.get(keys.VALUE, UNKNOWN_FIELD)
        meta = rec.get(keys.META, {})
        meta_str = f"  {meta}" if meta else ""
        print(f"  {ts}  {k}={v}{meta_str}")
    return 0


def _stats(ctx: _MetricsContext) -> int:
    for k, v in ctx.recorder.stats().items():
        print(f"  {k}: {v}")
    return 0


def _clear(ctx: _MetricsContext) -> int:
    if not ctx.options.yes:
        print("Use --yes to confirm clearing metrics.", file=sys.stderr)
        return 1
    result = ctx.recorder.clear(before=ctx.options.before)
    print(f"Removed {result['removed']} records.")
    return 0


def _report(ctx: _MetricsContext) -> int:
    from lib.metrics_report import build_metrics_report

    out_arg = ctx.options.report_out
    out_dir = (
        Path(out_arg).resolve()
        if out_arg
        else (Path.cwd() / defaults.TMP_DIR / "llm-wiki-metrics").resolve()
    )
    try:
        path = build_metrics_report(
            ctx.vault,
            ctx.cfg,
            out_dir,
            since=ctx.options.report_since,
            key=ctx.options.report_key,
        )
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"Metrics dashboard → {path}")
    print(f"  cd {path.parent} && python3 -m http.server 8890")
    return 0


def _summary(ctx: _MetricsContext) -> int:
    from lib.metrics_report import build_metrics_summary

    as_json = bool(ctx.options.summary_json)
    out = build_metrics_summary(
        ctx.vault,
        ctx.cfg,
        since=ctx.options.summary_since,
        key=ctx.options.summary_key,
        as_json=as_json,
    )
    if as_json:
        assert isinstance(out, dict)
        print(json.dumps(out, indent=2))
    else:
        assert isinstance(out, str)
        print(out)
    return 0


_HANDLERS: dict[str, Callable[[_MetricsContext], int]] = {
    "record": _record,
    "query": _query,
    "stats": _stats,
    "clear": _clear,
    "report": _report,
    "summary": _summary,
}


def cmd_metrics(args: argparse.Namespace) -> int:
    options = MetricsArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    ctx = _MetricsContext(options, vault, cfg, MetricsRecorder(vault, cfg))
    handler = _HANDLERS.get(options.command)
    if handler is None:
        print(USAGE, file=sys.stderr)
        return 1
    return handler(ctx)

"""Build metrics HTML report (Chart.js) and text/JSON summaries from JSONL."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from lib.config_keys import METRICS_DB_KEY, PERSONA
from lib.config_loader import resolve_storage_path
from lib.fields import COUNT, FIRST_TS, KEY_COUNT, LAST_TS, NAME, NUMERIC, RECORD_COUNT, ROWS
from lib.layout import TEMPLATES_DIR
from lib.metrics_charts import (
    DAYS_PER_WEEK,
    ISO_DATE_CHARS,
    _build_timeline_series,
    _latency_percentile_chart_data,
)
from lib.metrics_stats import aggregate_for_summary
from lib.paths import plugin_root
from lib.text_formats import DEFAULT_PERSONA_NAME, UTC_OFFSET_SUFFIX, UTF8

__all__ = [
    "DAYS_PER_WEEK",
    "ISO_DATE_CHARS",
    "aggregate_for_summary",
    "build_metrics_report",
    "build_metrics_summary",
    "iter_benchmark_lme_snapshots",
    "load_metrics_records",
]


def _default_since_iso(days: int = 30) -> str:
    dt = datetime.now(timezone.utc) - timedelta(days=days)
    return dt.replace(microsecond=0).isoformat().replace(UTC_OFFSET_SUFFIX, "Z")


def iter_benchmark_lme_snapshots(
    vault: Path,
    cfg: dict[str, Any],
    *,
    since: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Lines for ``benchmark.lme.recall_at_5`` (one row per LME run)."""
    recs = load_metrics_records(vault, cfg, since=since, limit=0)
    rows = [r for r in recs if str(r.get("key", "")) == "benchmark.lme.recall_at_5"]
    if limit > 0:
        return rows[-limit:]
    return rows


def load_metrics_records(
    vault: Path,
    cfg: dict[str, Any],
    *,
    since: str | None = None,
    key: str | None = None,
    limit: int = 0,
) -> list[dict[str, Any]]:
    """Read metrics JSONL from storage path (works even when metrics.enabled is false)."""
    from lib.metrics import read_metric_records

    path = resolve_storage_path(vault, cfg, METRICS_DB_KEY)
    if not path.is_file():
        return []
    return read_metric_records(path, key=key, since=since, limit=limit)


def build_metrics_summary(
    vault: Path,
    cfg: dict[str, Any],
    *,
    since: str | None = None,
    key: str | None = None,
    as_json: bool = False,
) -> str | dict[str, Any]:
    """
    Inline report for chat/terminal. Default time range: last 30 days when *since* is None.
    """
    eff_since = since if since is not None else _default_since_iso(30)
    records = load_metrics_records(vault, cfg, since=eff_since, key=key)
    agg = aggregate_for_summary(records)
    path = resolve_storage_path(vault, cfg, METRICS_DB_KEY)
    size_bytes = path.stat().st_size if path.is_file() else 0

    payload: dict[str, Any] = {
        "since": eff_since,
        "key_filter": key,
        "record_count": agg[RECORD_COUNT],
        "key_count": agg[KEY_COUNT],
        "first_ts": agg[FIRST_TS],
        "last_ts": agg[LAST_TS],
        "file_kb": round(size_bytes / 1024.0, 2),
        "rows": agg[ROWS],
    }
    if as_json:
        return payload

    if agg[FIRST_TS] and agg[LAST_TS]:
        title_range = f"{agg[FIRST_TS][:10]} to {agg[LAST_TS][:10]}"
    else:
        title_range = "no records"
    lines = [
        f"## Metrics Summary ({title_range})",
        "",
        "| Key | Count | Avg | P50 | P90 | P99 |",
        "|-----|------:|----:|----:|----:|----:|",
    ]
    for row in agg[ROWS]:
        if row.get(NUMERIC):
            lines.append(
                f"| {row['key']} | {row[COUNT]} | {row['avg']} | {row['p50']} | "
                f"{row['p90']} | {row['p99']} |"
            )
        else:
            lines.append(f"| {row['key']} | {row[COUNT]} | — | — | — | — |")
    lines.append("")
    lines.append(
        f"Records: {agg[RECORD_COUNT]} | File: {payload['file_kb']} KB | Keys: {agg[KEY_COUNT]}"
    )
    return "\n".join(lines)


def _report_payload(
    meta: dict[str, Any], records: list[dict[str, Any]], agg: dict[str, Any]
) -> dict[str, Any]:
    """The JSON blob embedded in the dashboard template."""
    labels, series = _build_timeline_series(records)
    dist_labels = sorted({r.get("key", "?") for r in records})
    dist_counts = []
    for kl in dist_labels:
        dist_counts.append(sum(1 for r in records if r.get("key") == kl))
    return {
        "meta": meta,
        "timeline": {"labels": labels, "series": series},
        "distribution": {"labels": dist_labels, "counts": dist_counts},
        "latency_bars": _latency_percentile_chart_data(agg[ROWS]),
    }


def build_metrics_report(
    vault: Path,
    cfg: dict[str, Any],
    out_dir: Path,
    *,
    since: str | None = None,
    key: str | None = None,
) -> Path:
    """
    Write Chart.js HTML dashboard to out_dir/index.html.
    Default time range: last 30 days when *since* is None.
    """
    eff_since = since if since is not None else _default_since_iso(30)
    records = load_metrics_records(vault, cfg, since=eff_since, key=key)
    agg = aggregate_for_summary(records)
    path = resolve_storage_path(vault, cfg, METRICS_DB_KEY)
    size_bytes = path.stat().st_size if path.is_file() else 0

    report_meta: dict[str, Any] = {
        "persona_name": str((cfg.get(PERSONA) or {}).get(NAME) or DEFAULT_PERSONA_NAME),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "vault_path": str(vault.resolve()),
        "metrics_path": str(path),
        "since": eff_since,
        "key_filter": key,
        "record_count": agg[RECORD_COUNT],
        "key_count": agg[KEY_COUNT],
        "first_ts": agg[FIRST_TS],
        "last_ts": agg[LAST_TS],
        "size_bytes": size_bytes,
    }
    payload = _report_payload(report_meta, records, agg)

    tpl_root = plugin_root() / TEMPLATES_DIR / "metrics-report"
    tpl_html = tpl_root / "index.html"
    if not tpl_html.is_file():
        raise FileNotFoundError(f"Missing metrics report template: {tpl_html}")

    raw = tpl_html.read_text(encoding=UTF8)
    json_blob = json.dumps(payload, ensure_ascii=False)
    if "__METRICS_DATA_JSON__" not in raw:
        raise ValueError("Template missing __METRICS_DATA_JSON__ placeholder")
    html_out = raw.replace("__METRICS_DATA_JSON__", json_blob)

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "index.html"
    out_path.write_text(html_out, encoding=UTF8)
    return out_path

"""Chart.js series built from metrics records."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from lib.fields import NUMERIC, VALUE
from lib.metrics_stats import _to_float
from lib.text_formats import UTC_OFFSET_SUFFIX

ISO_DATE_CHARS = 10
DAYS_PER_WEEK = 7

_PALETTE = [
    "#38bdf8",
    "#a78bfa",
    "#67C4FF",
    "#9B82FF",
    "#69BFFF",
    "#c084fc",
    "#22d3ee",
    "#818cf8",
]


def _bucket_label(ts: str, use_day: bool) -> str:
    """Normalize ISO ts to bucket key for charts."""
    if not ts or len(ts) < ISO_DATE_CHARS:
        return ts
    if use_day:
        return ts[:10]
    if "T" in ts:
        return ts[:13]
    return ts[:10]


def _use_day_buckets(ts_list: list[str]) -> bool:
    """Bucket by day when the records span more than a week, else by hour."""
    first = min(ts_list)
    last = max(ts_list)
    try:
        d0 = datetime.fromisoformat(first.replace("Z", UTC_OFFSET_SUFFIX))
        d1 = datetime.fromisoformat(last.replace("Z", UTC_OFFSET_SUFFIX))
        span_days = max(1, (d1 - d0).days + 1)
    except ValueError:
        span_days = 30
    return span_days > DAYS_PER_WEEK


def _bucketed_values(
    records: list[dict[str, Any]], *, use_day: bool, numeric_keys_only: bool
) -> dict[str, list[tuple[str, float]]]:
    key_nums: dict[str, list[tuple[str, float]]] = {}
    for r in records:
        k = str(r.get("key", "?"))
        v = _to_float(r.get(VALUE))
        if v is None and numeric_keys_only:
            continue
        ts = r.get("ts", "")
        if not ts:
            continue
        b = _bucket_label(ts, use_day)
        val = v if v is not None else 0.0
        key_nums.setdefault(k, []).append((b, val))
    return key_nums


def _series_entry(
    idx: int, key: str, pairs: list[tuple[str, float]], labels: list[str]
) -> dict[str, Any]:
    bucket_sum: dict[str, list[float]] = {}
    for b, val in pairs:
        bucket_sum.setdefault(b, []).append(val)
    data = []
    for lab in labels:
        vals = bucket_sum.get(lab, [])
        data.append(round(sum(vals) / len(vals), 4) if vals else None)
    return {
        "key": key,
        "label": key,
        "data": data,
        "borderColor": _PALETTE[idx % len(_PALETTE)],
        "backgroundColor": _PALETTE[idx % len(_PALETTE)] + "33",
    }


def _build_timeline_series(
    records: list[dict[str, Any]],
    *,
    numeric_keys_only: bool = True,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Returns sorted bucket labels and series {key, data aligned to labels}."""
    if not records:
        return [], []
    ts_list = [r.get("ts", "") for r in records if r.get("ts")]
    if not ts_list:
        return [], []
    key_nums = _bucketed_values(
        records, use_day=_use_day_buckets(ts_list), numeric_keys_only=numeric_keys_only
    )
    if not key_nums:
        return [], []

    all_buckets: set[str] = set()
    for pairs in key_nums.values():
        for b, _ in pairs:
            all_buckets.add(b)
    labels = sorted(all_buckets)

    series = [
        _series_entry(idx, k, pairs, labels)
        for idx, (k, pairs) in enumerate(sorted(key_nums.items())[:12])
    ]
    return labels, series


def _latency_percentile_chart_data(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Bar chart: p50/p90/p99 for keys ending in _ms or numeric rows."""
    ms_rows = [r for r in rows if r.get(NUMERIC) and str(r["key"]).endswith("_ms")]
    if not ms_rows:
        ms_rows = [r for r in rows if r.get(NUMERIC)]
    labels = [r["key"] for r in ms_rows[:12]]
    return {
        "labels": labels,
        "p50": [r.get("p50", 0) for r in ms_rows[:12]],
        "p90": [r.get("p90", 0) for r in ms_rows[:12]],
        "p99": [r.get("p99", 0) for r in ms_rows[:12]],
    }

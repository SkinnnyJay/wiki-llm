"""Numeric aggregation of metrics records."""

from __future__ import annotations

import math
from typing import Any

from lib.fields import NUMERIC, VALUE


def _percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    k = (n - 1) * p / 100.0
    f = int(math.floor(k))
    c = min(f + 1, n - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def _to_float(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            return None
    return None


def aggregate_for_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Group by key: counts, numeric stats, non-numeric keys."""
    by_key: dict[str, list[dict[str, Any]]] = {}
    for r in records:
        k = str(r.get("key", "?"))
        by_key.setdefault(k, []).append(r)

    rows: list[dict[str, Any]] = []
    for k, items in sorted(by_key.items()):
        nums: list[float] = []
        for r in items:
            f = _to_float(r.get(VALUE))
            if f is not None:
                nums.append(f)
        nums.sort()
        row: dict[str, Any] = {"key": k, "count": len(items)}
        if nums:
            row[NUMERIC] = True
            row["avg"] = round(sum(nums) / len(nums), 3)
            row["p50"] = round(_percentile(nums, 50), 3)
            row["p90"] = round(_percentile(nums, 90), 3)
            row["p99"] = round(_percentile(nums, 99), 3)
        else:
            row[NUMERIC] = False
        rows.append(row)

    ts_list = [r.get("ts", "") for r in records if r.get("ts")]
    first_ts = min(ts_list) if ts_list else ""
    last_ts = max(ts_list) if ts_list else ""
    return {
        "rows": rows,
        "record_count": len(records),
        "key_count": len(by_key),
        "first_ts": first_ts,
        "last_ts": last_ts,
    }

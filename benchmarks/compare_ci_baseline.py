#!/usr/bin/env python3
"""Compare an LME smoke summary against a tracked CI baseline.

Fails when actual recall_at_5 < max(min_recall_at_5, recall_at_5 - epsilon).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from benchmarks.keys import (
    DEFAULT_RESULTS_DIR,
    ENCODING,
    MAIN_MODULE,
    RECALL_AT_5,
    SUITE,
    SUMMARY,
    VAULT_FLAG,
)


def _load_summary(*, summary: Path | None, vault: Path | None) -> dict:
    if summary is not None:
        data = json.loads(summary.read_text(encoding=ENCODING))
        return data[SUMMARY] if isinstance(data.get(SUMMARY), dict) else data
    if vault is None:
        raise SystemExit(
            "Provide --summary PATH or --vault PATH (reads latest .benchmarks/runs/*.json)"
        )
    runs_dir = vault / DEFAULT_RESULTS_DIR / "runs"
    runs = sorted(runs_dir.glob("*.json")) if runs_dir.is_dir() else []
    if not runs:
        raise SystemExit(f"No benchmark run sidecar under {runs_dir}")
    data = json.loads(runs[-1].read_text(encoding=ENCODING))
    return data[SUMMARY] if isinstance(data.get(SUMMARY), dict) else data


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline", type=Path, required=True, help="Tracked baseline JSON")
    ap.add_argument("--summary", type=Path, default=None, help="Smoke summary or sidecar JSON")
    ap.add_argument(
        VAULT_FLAG, type=Path, default=None, help="Vault with .benchmarks/runs sidecars"
    )
    args = ap.parse_args()

    baseline = json.loads(args.baseline.read_text(encoding=ENCODING))
    summary = _load_summary(summary=args.summary, vault=args.vault)

    try:
        actual = float(summary[RECALL_AT_5])
    except (KeyError, TypeError, ValueError) as exc:
        print(f"Smoke summary missing recall_at_5: {exc}", file=sys.stderr)
        return 2

    recorded = float(baseline.get(RECALL_AT_5, baseline.get("min_recall_at_5", 0.0)))
    epsilon = float(baseline.get("epsilon", 0.05))
    min_floor = float(baseline.get("min_recall_at_5", 0.0))
    threshold = max(min_floor, recorded - epsilon)

    print(
        f"suite={baseline.get(SUITE)} limit={baseline.get('limit')} "
        f"recall_at_5={actual} threshold={threshold} "
        f"(baseline.recall_at_5={recorded} epsilon={epsilon} min_recall_at_5={min_floor})"
    )
    if actual < threshold:
        print(
            f"FAIL: recall_at_5 {actual} is below threshold {threshold}",
            file=sys.stderr,
        )
        return 1
    print("OK: within baseline tolerance")
    return 0


if __name__ == MAIN_MODULE:
    raise SystemExit(main())

"""One reader decides what a metric record is and what a bad line does.

`MetricsRecorder.query` used `_parse_metric_record` (rejects any non-mapping,
coerces `ts` with `str()`), while `metrics_report.load_metrics_records` hand-rolled
`json.loads` and compared `rec.get("ts", "")` directly. So a line that is valid
JSON but not an object -- `[1,2]` -- was silently skipped by the first and raised
AttributeError in the second, taking down `metrics summary`, `metrics report`, and
`benchmark report/history/compare` while `metrics query` on the same file worked.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from lib.config_loader import DEFAULTS, deep_merge  # noqa: E402
from lib.metrics import (  # noqa: E402
    MetricsRecorder,
    iter_metric_records,
    read_metric_records,
)
from lib.metrics_report import load_metrics_records  # noqa: E402

# blank line, non-JSON, bare array, numeric ts, and two good records
HOSTILE = "\n".join(
    [
        "",
        "not json at all",
        "[1, 2]",
        '"just a string"',
        json.dumps({"key": "a", "value": 1, "ts": 20260101}),
        json.dumps({"key": "a", "value": 2, "ts": "2026-01-02"}),
        json.dumps({"key": "b", "value": 3, "ts": "2026-01-03"}),
    ]
) + "\n"


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    v = tmp_path / "llm-wiki"
    v.mkdir()
    (v / "config.json").write_text("{}", encoding="utf-8")
    (v / ".metrics.jsonl").write_text(HOSTILE, encoding="utf-8")
    return v


def _cfg() -> dict:
    return deep_merge(DEFAULTS, {"metrics": {"enabled": True}})


def test_hostile_lines_do_not_crash_either_reader(vault: Path) -> None:
    path = vault / ".metrics.jsonl"
    direct = read_metric_records(path)
    via_report = load_metrics_records(vault, _cfg())
    assert direct == via_report, "the two readers must agree"
    assert len(direct) == 3, direct


def test_numeric_timestamp_does_not_raise_on_since_filter(vault: Path) -> None:
    """`rec.get("ts", "") < since` raised TypeError against an int ts.

    str(20260101) == "20260101" sorts *after* "2026-01-02" lexically, so the
    numeric record is kept. The point is that filtering completes at all.
    """
    got = read_metric_records(vault / ".metrics.jsonl", since="2026-01-02")
    assert [r["key"] for r in got] == ["a", "a", "b"]


def test_key_filter(vault: Path) -> None:
    got = read_metric_records(vault / ".metrics.jsonl", key="a")
    assert len(got) == 2 and all(r["key"] == "a" for r in got)


def test_limit_takes_the_most_recent(vault: Path) -> None:
    got = read_metric_records(vault / ".metrics.jsonl", limit=1)
    assert [r["key"] for r in got] == ["b"]


def test_iterator_reports_unparseable_lines_as_none(vault: Path) -> None:
    rows = list(iter_metric_records(vault / ".metrics.jsonl"))
    assert sum(1 for _raw, rec in rows if rec is None) == 3
    assert sum(1 for _raw, rec in rows if rec is not None) == 3


def test_missing_file_is_empty_not_an_error(tmp_path: Path) -> None:
    assert read_metric_records(tmp_path / "nope.jsonl") == []
    assert list(iter_metric_records(tmp_path / "nope.jsonl")) == []


def test_recorder_query_matches_the_shared_reader(vault: Path) -> None:
    rec = MetricsRecorder(vault, _cfg())
    assert rec.query() == read_metric_records(vault / ".metrics.jsonl", limit=100)


def test_history_is_readable_after_metrics_are_disabled(vault: Path) -> None:
    """Disabling metrics stops new writes; it must not erase read access.

    `cmd_metrics` worked around the old read-gate by mutating the live config
    dict to force `enabled = True`.
    """
    off = deep_merge(DEFAULTS, {"metrics": {"enabled": False}})
    rec = MetricsRecorder(vault, off)
    assert len(rec.query()) == 3
    assert rec.stats()["records"] == 3
    before = (vault / ".metrics.jsonl").read_text(encoding="utf-8")
    rec.record("ignored", 1)
    assert (vault / ".metrics.jsonl").read_text(encoding="utf-8") == before


def test_clear_preserves_lines_it_cannot_parse(vault: Path) -> None:
    rec = MetricsRecorder(vault, _cfg())
    out = rec.clear(before="2026-01-03")
    # Only the "2026-01-02" record precedes the cutoff: str(20260101) sorts after
    # it lexically, and "2026-01-03" is not < itself.
    assert out["removed"] == 1
    remaining = (vault / ".metrics.jsonl").read_text(encoding="utf-8")
    assert "not json at all" in remaining
    assert "[1, 2]" in remaining
    assert '"key": "b"' in remaining
    assert '"ts": "2026-01-02"' not in remaining

"""``qa_record`` writes ``<name>-<timestamp>.jsonl``; ``qa_extract_fixture`` reads it back.

``path.stem.split("-")[0]`` truncated every hyphenated scenario name — and all of
``RECORD_SCENARIOS`` is hyphenated, so ``cli-smoke-<ts>.jsonl`` produced ``"cli"``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from qa_extract_fixture import scenario_name  # noqa: E402
from qa_record import RECORD_SCENARIOS, recording_path  # noqa: E402

TS = "20260822T101112Z"  # qa_record's %Y%m%dT%H%M%SZ — no hyphens


@pytest.mark.parametrize("name", [s["name"] for s in RECORD_SCENARIOS])
def test_scenario_name_round_trips(name: str) -> None:
    assert scenario_name(recording_path(name, TS)) == name


def test_every_shipped_scenario_is_hyphenated() -> None:
    """If this ever stops holding the regression stops being observable."""
    assert all("-" in s["name"] for s in RECORD_SCENARIOS)


def test_single_segment_name_survives() -> None:
    assert scenario_name(Path("solo.jsonl")) == "solo"

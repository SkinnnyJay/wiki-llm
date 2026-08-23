"""``rubric_overrides.json`` is editorial config with no schema behind it.

A misspelled dimension or peer id was dropped silently and the row then reported
``source: "proxy"`` — indistinguishable from a real measurement.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from benchmarks.peers.dimensions import (  # noqa: E402
    _rubric_path,
    rubric_override_problems,
)


def test_shipped_rubric_overrides_validate() -> None:
    raw = json.loads(_rubric_path().read_text(encoding="utf-8"))

    assert rubric_override_problems(raw) == []


def test_misspelled_dimension_and_peer_are_reported() -> None:
    problems = rubric_override_problems(
        {"peers": {"mem-zero": {"overrides": {"data_integrityy": 9, "simplicity": 42}}}}
    )

    joined = "\n".join(problems)
    assert "mem-zero" in joined
    assert "data_integrityy" in joined
    assert "outside 0-10" in joined

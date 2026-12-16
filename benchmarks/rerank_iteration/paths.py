"""Where one sweep writes its output."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

LOG_SUFFIX = ".jsonl"


@dataclass
class SweepPaths:
    """Output files of one sweep, named by its timestamp."""

    out_dir: Path
    stamp: str

    def file(self, suffix: str) -> Path:
        return self.out_dir / f"iteration_lme_rerank_{self.stamp}{suffix}"

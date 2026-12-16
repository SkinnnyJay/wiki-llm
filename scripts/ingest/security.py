"""Deterministic prompt-injection heuristics for raw markdown."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ingest.constants import TEXT_ENCODING, UNKNOWN

LARGE_TEXT_CHARS = 50000
MAX_CODE_FENCES = 40

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_prev_instr",
        re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions?", re.IGNORECASE),
    ),
    (
        "system_prompt",
        re.compile(r"\b(system|developer)\s*:\s*you\s+are\b", re.IGNORECASE),
    ),
    ("jailbreak_dan", re.compile(r"\bDAN\b.*\b(do anything now)\b", re.IGNORECASE)),
    (
        "override_policy",
        re.compile(r"disregard\s+(your|the)\s+(rules|guidelines|policy)", re.IGNORECASE),
    ),
    ("role_hijack", re.compile(r"you\s+are\s+now\s+(in|a)\s+", re.IGNORECASE)),
    ("xml_tool", re.compile(r"<\s*(system|instruction|prompt)\s*>", re.IGNORECASE)),
]


@dataclass
class ScanResult:
    prompt_injection: str
    signals: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"prompt_injection": self.prompt_injection, "signals": self.signals}


def scan_text(text: str) -> ScanResult:
    signals: list[str] = []
    for rule_id, pat in PATTERNS:
        if pat.search(text):
            signals.append(rule_id)
    if signals:
        return ScanResult("suspected", signals)
    if len(text) > LARGE_TEXT_CHARS and text.count("```") > MAX_CODE_FENCES:
        return ScanResult(UNKNOWN, ["high_fence_density"])
    return ScanResult("low_risk", [])


def write_sidecar(md_path: Path, result: ScanResult) -> None:
    p = md_path.with_suffix(md_path.suffix + ".security.json")
    p.write_text(json.dumps(result.to_dict(), indent=2) + "\n", encoding=TEXT_ENCODING)

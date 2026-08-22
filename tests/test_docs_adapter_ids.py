"""Every `llm-wiki ingest <id>` in docs must name a registered adapter.

Three documents instructed agents to run `llm-wiki ingest marker`; the registered
id is `pdf-marker`, so the command exits non-zero via
`registry.run_ingest`'s "Unknown adapter" SystemExit. The existing doc guard in
plugin_contracts.test.py skips `references/` entirely and only inspects the first
token after `llm-wiki`, so `ingest marker` passed both checks.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from ingest.registry import adapter_map  # noqa: E402

_FENCE = re.compile(r"^```")
_INGEST = re.compile(r"\bllm-wiki\s+ingest\s+([A-Za-z0-9][A-Za-z0-9._-]*)")

_DOC_ROOTS = ("skills", "commands", "docs", "agents")


def _doc_files() -> list[Path]:
    out: list[Path] = []
    for root in _DOC_ROOTS:
        out.extend(sorted((REPO / root).rglob("*.md")))
    return out


def _fenced_ingest_tokens(text: str) -> list[tuple[int, str]]:
    """Only look inside fenced code blocks — prose mentions are not commands."""
    hits: list[tuple[int, str]] = []
    in_fence = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        if _FENCE.match(line.strip()):
            in_fence = not in_fence
            continue
        if not in_fence:
            continue
        for m in _INGEST.finditer(line):
            token = m.group(1)
            if token.startswith("-") or token.startswith("<") or token.startswith("$"):
                continue
            hits.append((lineno, token))
    return hits


@pytest.mark.parametrize("path", _doc_files(), ids=lambda p: str(p.relative_to(REPO)))
def test_ingest_adapter_ids_in_docs_are_registered(path: Path) -> None:
    known = set(adapter_map())
    text = path.read_text(encoding="utf-8", errors="replace")
    bad = [
        f"{path.relative_to(REPO)}:{lineno} -> 'llm-wiki ingest {tok}'"
        for lineno, tok in _fenced_ingest_tokens(text)
        if tok not in known
    ]
    assert not bad, "unknown adapter id(s):\n" + "\n".join(bad) + f"\nregistered: {sorted(known)}"

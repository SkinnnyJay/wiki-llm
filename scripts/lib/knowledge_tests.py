"""Knowledge regression tests: assert compiled wiki still contains claims."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from lib.fields import NAME, PAGE, PATH
from lib.layout import JSON_SUFFIX, MARKDOWN_GLOB, TESTS, WIKI
from lib.text_formats import DECODE_REPLACE, UTF8


def load_knowledge_tests(path: Path) -> list[dict[str, Any]]:
    """Load YAML-ish or JSON test file. Prefer JSON; simple YAML subset if .yml."""
    text = path.read_text(encoding=UTF8)
    if path.suffix.lower() in (JSON_SUFFIX,):
        data = json.loads(text)
    else:
        try:
            import yaml  # type: ignore[import-untyped]

            data = yaml.safe_load(text)
        except Exception:
            data = json.loads(text)
    if isinstance(data, dict) and TESTS in data:
        data = data[TESTS]
    if not isinstance(data, list):
        raise ValueError("knowledge tests must be a list or {tests: [...]}")
    return [t for t in data if isinstance(t, dict)]


def _as_needles(value: Any) -> Any:
    return [value] if isinstance(value, str) else value


def _all_wiki_text(wiki: Path) -> str:
    chunks = []
    if wiki.is_dir():
        for p in wiki.rglob(MARKDOWN_GLOB):
            if ".og" in p.parts:
                continue
            chunks.append(p.read_text(encoding=UTF8, errors=DECODE_REPLACE))
    return "\n".join(chunks)


def _needle_failure(body: str, contains: Any, absent: Any) -> str | None:
    """The last violated assertion's description, or None when both kinds hold."""
    detail = None
    for needle in contains:
        if str(needle) not in body:
            detail = f"missing contains: {needle!r}"
            break
    for needle in absent:
        if str(needle) in body:
            detail = f"found absent: {needle!r}"
            break
    return detail


def _run_one(vault: Path, t: dict[str, Any]) -> dict[str, Any]:
    tid = str(t.get("id") or t.get(NAME) or "unnamed")
    rel = t.get(PATH) or t.get(PAGE)
    contains = _as_needles(t.get("contains") or [])
    absent = _as_needles(t.get("absent") or [])
    body = ""
    failure: str | None = None
    if rel:
        p = vault / WIKI / str(rel)
        if not p.is_file():
            failure = f"missing page {rel}"
        else:
            body = p.read_text(encoding=UTF8, errors=DECODE_REPLACE)
    else:
        body = _all_wiki_text(vault / WIKI)
    if failure is None:
        failure = _needle_failure(body, contains, absent)
    return {"id": tid, "ok": failure is None, "detail": failure or "", "path": rel}


def run_knowledge_tests(vault: Path, tests: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Each test: {id, path?: wiki-relative, contains?: str|list, absent?: str|list}
    Default path: wiki/ (search all md) if path omitted — prefer explicit path.
    """
    results = [_run_one(vault, t) for t in tests]
    failed = sum(1 for r in results if not r["ok"])
    return {
        "ok": failed == 0,
        "failed": failed,
        "total": len(tests),
        "results": results,
    }

"""Claim IR: extract citation-backed claims from compiled wiki pages."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from lib.choices import CLAIM, CLAIMS, STUBS, UNCITED
from lib.fields import CONFIDENCE, PAGE, SOURCES, TEXT
from lib.layout import CLAIMS_FILE, MARKDOWN_GLOB, OUTPUTS_DIR, RAW_PREFIX, WIKI
from lib.text_formats import DECODE_REPLACE, UTF8
from lib.wiki_schema import SCHEMA_EXEMPT_NAMES, parse_wiki_frontmatter

_SOURCE_INLINE = re.compile(
    r"(?:source|cite[sd]?)\s*:\s*`?(raw/[^\s`|]+)`?",
    re.IGNORECASE,
)
_BACKTICK_RAW = re.compile(r"`(raw/[^`]+)`")
_CLAIM_LINE = re.compile(r"^[-*]\s+(.+)$")


def _claim_id(page: str, text: str) -> str:
    raw = f"{page}|{text.strip()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def normalize_raw_rel(raw_rel: str) -> str:
    """
    Normalize to vault-relative ``raw/...`` form.

    Rejects absolute paths and ``..`` segments so surgical ``--raw`` cannot
    escape the vault as a future filesystem target.
    """
    s = (raw_rel or "").strip().replace("\\", "/")
    if not s:
        raise ValueError("raw path is empty")
    if s.startswith("/") or (len(s) > 1 and s[1] == ":"):
        raise ValueError(f"raw path must be vault-relative, not absolute: {raw_rel!r}")
    while s.startswith("./"):
        s = s[2:]
    s = s.removeprefix("llm-wiki/")
    if not s.startswith(RAW_PREFIX):
        s = f"{RAW_PREFIX}{s}"
    parts = [p for p in s.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise ValueError(f"raw path must not contain '..': {raw_rel!r}")
    if not parts or parts[0] != "raw":
        raise ValueError(f"raw path must stay under raw/: {raw_rel!r}")
    return "/".join(parts)


def page_sources_list(fm: dict[str, Any]) -> list[str]:
    page_sources = fm.get(SOURCES) or fm.get("llm_wiki_sources") or []
    if isinstance(page_sources, str):
        page_sources = [page_sources]
    return [str(s).replace("\\", "/") for s in page_sources]


def pages_citing_raw(vault: Path, raw_rel: str) -> list[str]:
    """Return wiki-relative paths (``topic.md``) that cite ``raw_rel`` in sources or body."""
    needle = normalize_raw_rel(raw_rel)
    wiki = vault / WIKI
    if not wiki.is_dir():
        return []
    out: list[str] = []
    for path in sorted(wiki.rglob(MARKDOWN_GLOB)):
        if ".og" in path.parts:
            continue
        rel = path.relative_to(wiki).as_posix()
        text = path.read_text(encoding=UTF8, errors=DECODE_REPLACE)
        fm, body = parse_wiki_frontmatter(text)
        sources = page_sources_list(fm)
        cited = False
        for s in sources:
            try:
                if normalize_raw_rel(s) == needle:
                    cited = True
                    break
            except ValueError:
                continue
        if cited or needle in body.replace("\\", "/"):
            out.append(rel)
    return out


def extract_claims_from_text(page_rel: str, text: str) -> list[dict[str, Any]]:
    """
    Heuristic claim extraction from wiki markdown.

    - Prefer bullet lines that cite ``raw/...`` paths.
    - Attach page frontmatter ``sources`` / ``confidence`` when present.
    """
    fm, body = parse_wiki_frontmatter(text)
    page_sources = page_sources_list(fm)
    conf = fm.get(CONFIDENCE)
    try:
        conf_f = float(conf) if conf is not None else None
    except (TypeError, ValueError):
        conf_f = None

    claims: list[dict[str, Any]] = []
    for line in body.splitlines():
        m = _CLAIM_LINE.match(line.strip())
        if not m:
            continue
        content = m.group(1).strip()
        inline = [x.strip() for x in _SOURCE_INLINE.findall(content)]
        ticks = [x.strip() for x in _BACKTICK_RAW.findall(content)]
        sources = list(dict.fromkeys([*inline, *ticks]))
        if sources:
            uncited = False
        elif page_sources:
            sources = list(page_sources)
            uncited = False
        else:
            sources = []
            uncited = True
        claims.append(
            {
                "id": _claim_id(page_rel, content),
                "page": page_rel,
                "text": content,
                "sources": sources,
                "confidence": conf_f,
                "uncited": uncited,
            }
        )
    return claims


def extract_vault_claims(
    vault: Path, *, only_pages: list[str] | None = None
) -> list[dict[str, Any]]:
    wiki = vault / WIKI
    if not wiki.is_dir():
        return []
    # None = full vault; an empty list is a surgical scope with zero pages.
    allow: set[str] | None = (
        None if only_pages is None else {p.replace("\\", "/") for p in only_pages}
    )
    out: list[dict[str, Any]] = []
    for path in sorted(wiki.rglob(MARKDOWN_GLOB)):
        if ".og" in path.parts or path.name in SCHEMA_EXEMPT_NAMES:
            continue
        rel = path.relative_to(wiki).as_posix()
        if allow is not None and rel not in allow and path.name not in allow:
            continue
        text = path.read_text(encoding=UTF8, errors=DECODE_REPLACE)
        out.extend(extract_claims_from_text(rel, text))
    return out


def write_claims_index(
    vault: Path,
    claims: list[dict[str, Any]] | None = None,
    *,
    only_pages: list[str] | None = None,
) -> Path:
    """
    Write ``outputs/claims.json``.

    When ``only_pages`` is set (including empty), merge updated claims for those
    pages into any existing index (surgical recompile).
    """
    if claims is None:
        claims = extract_vault_claims(vault, only_pages=only_pages)

    out_dir = vault / OUTPUTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / CLAIMS_FILE

    if only_pages is not None:
        allow = {p.replace("\\", "/") for p in only_pages}
        existing: list[dict[str, Any]] = []
        if path.is_file():
            try:
                prev = json.loads(path.read_text(encoding=UTF8))
                existing = list(prev.get(CLAIMS) or [])
            except (OSError, json.JSONDecodeError, TypeError):
                existing = []
        kept = [c for c in existing if str(c.get(PAGE, "")).replace("\\", "/") not in allow]
        claims = kept + list(claims)

    payload = {
        "count": len(claims),
        "uncited": sum(1 for c in claims if c.get(UNCITED)),
        "claims": claims,
    }
    from lib.json_index import atomic_write_json

    atomic_write_json(path, payload)
    return path


def uncited_claim_issues(claims: list[dict[str, Any]]) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    for c in claims:
        if c.get(UNCITED):
            issues.append(
                {
                    "code": "uncited_claim",
                    "path": str(c.get(PAGE)),
                    "message": f"claim lacks sources: {str(c.get(TEXT))[:80]}",
                }
            )
    return issues


def write_claim_stubs(
    vault: Path,
    claims: list[dict[str, Any]] | None = None,
    *,
    only_pages: list[str] | None = None,
) -> dict[str, Any]:
    """
    Write draft topic stubs under ``outputs/stubs/`` (never ``wiki/``).

    Opt-in helper for ``compile --stubs`` / ``compile.auto_stubs``.
    One markdown file per unique source basename or claim id.
    """
    if claims is None:
        claims = extract_vault_claims(vault, only_pages=only_pages)
    out_dir = vault / OUTPUTS_DIR / STUBS
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for c in claims:
        sources = [str(s) for s in (c.get(SOURCES) or [])]
        slug_src = sources[0] if sources else str(c.get("id") or CLAIM)
        slug = Path(slug_src).stem.replace(" ", "-")[:48] or CLAIM
        cid = str(c.get("id") or _claim_id(str(c.get(PAGE)), str(c.get(TEXT))))
        fname = f"{slug}-{cid[:8]}.md"
        path = out_dir / fname
        page = str(c.get(PAGE) or "")
        text = str(c.get(TEXT) or "").strip()
        src_lines = "\n".join(f"  - {s}" for s in sources) or "  - (none)"
        body = (
            "---\n"
            f"title: Stub from {page or CLAIM}\n"
            "review_required: true\n"
            f"sources:\n{src_lines}\n"
            "confidence: 0.3\n"
            "---\n\n"
            f"# Stub: {slug}\n\n"
            f"Draft from compiled claim on `{page}`.\n\n"
            f"- {text}\n\n"
            "_Promote into `wiki/` only after review (never auto-merged)._\n"
        )
        path.write_text(body, encoding=UTF8)
        written.append(f"outputs/stubs/{fname}")
    return {"ok": True, "count": len(written), "paths": written[:50]}

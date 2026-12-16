"""The individual wiki health checks behind ``lint_vault``."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.choices import STALE
from lib.fields import EDGES, NODES, REVIEW_REQUIRED, SOURCE, TARGET
from lib.layout import INDEX_FILE, MARKDOWN_GLOB, OUTPUTS_DIR, TAGS_INDEX_FILE, WIKI
from lib.sitegen import collect_wiki
from lib.text_formats import DECODE_REPLACE, TRUE_TEXT, UTF8
from lib.wiki_schema import (
    SCHEMA_EXEMPT_NAMES,
    is_stale,
    parse_wiki_frontmatter,
    validate_page_schema,
)

Issue = dict[str, str]


@dataclass(frozen=True)
class PageRules:
    """Which per-page checks run, and on which pages."""

    check_schema: bool
    require_sources: bool
    require_updated: bool
    check_stale: bool
    # None = full vault; an empty set is a surgical scope with zero pages.
    page_allow: set[str] | None


def _wiki_md_files(wiki: Path) -> list[Path]:
    if not wiki.is_dir():
        return []
    out: list[Path] = []
    for p in wiki.rglob(MARKDOWN_GLOB):
        if ".og" in p.parts:
            continue
        out.append(p)
    return sorted(out)


def _rel_wiki_id(vault: Path, path: Path) -> str:
    try:
        return path.relative_to(vault / WIKI).as_posix()
    except ValueError:
        return path.name


def _index_link_targets(index_text: str) -> set[str]:
    indexed_targets: set[str] = set()
    for line in index_text.splitlines():
        if "[[" not in line:
            continue
        i = 0
        while True:
            a = line.find("[[", i)
            if a < 0:
                break
            b = line.find("]]", a)
            if b < 0:
                break
            raw = line[a + 2 : b].split("|", 1)[0].strip()
            if raw:
                indexed_targets.add(raw.replace("\\", "/"))
                if not raw.endswith(".md"):
                    indexed_targets.add(raw + ".md")
            i = b + 2
    return indexed_targets


def broken_link_issues(vault: Path, cfg: dict[str, Any]) -> list[Issue]:
    issues: list[Issue] = []
    graph = collect_wiki(vault, cfg)
    ids = {n["id"] for n in graph.get(NODES, [])}
    seen_link: set[tuple[str, str]] = set()
    for e in graph.get(EDGES, []):
        tgt = e.get(TARGET)
        src = e.get(SOURCE)
        if tgt not in ids:
            key = (str(src), str(tgt))
            if key not in seen_link:
                issues.append(
                    {
                        "code": "broken_wikilink",
                        "path": str(src),
                        "message": f"broken wikilink → {tgt}",
                    }
                )
                seen_link.add(key)
    return issues


def _is_linked(path: Path, rel: str, indexed_targets: set[str]) -> bool:
    stem = path.stem
    return (
        rel in indexed_targets
        or path.name in indexed_targets
        or stem in indexed_targets
        or f"{stem}.md" in indexed_targets
    )


def _one_page_issues(path: Path, rel: str, rules: PageRules) -> list[Issue]:
    """Schema, staleness and review-flag issues for one page."""
    issues: list[Issue] = []
    text = path.read_text(encoding=UTF8, errors=DECODE_REPLACE)
    fm, _ = parse_wiki_frontmatter(text)
    if rules.check_schema:
        for msg in validate_page_schema(
            path,
            text,
            require_sources=rules.require_sources,
            require_updated=rules.require_updated,
        ):
            issues.append({"code": "schema", "path": rel, "message": msg})
    if rules.check_stale and is_stale(fm, mtime=path.stat().st_mtime):
        issues.append(
            {
                "code": STALE,
                "path": rel,
                "message": "past stale_after since updated/last_verified",
            }
        )
    rr = fm.get(REVIEW_REQUIRED)
    if rr is True or str(rr).lower() in (TRUE_TEXT, "1"):
        issues.append(
            {
                "code": REVIEW_REQUIRED,
                "path": rel,
                "message": "review_required: true",
            }
        )
    return issues


def page_issues(vault: Path, rules: PageRules) -> list[Issue]:
    wiki = vault / WIKI
    index = wiki / INDEX_FILE
    index_text = index.read_text(encoding=UTF8, errors=DECODE_REPLACE) if index.is_file() else ""
    indexed_targets = _index_link_targets(index_text)

    issues: list[Issue] = []
    allow = rules.page_allow
    for path in _wiki_md_files(wiki):
        rel = _rel_wiki_id(vault, path)
        if path.name in SCHEMA_EXEMPT_NAMES:
            continue
        if allow is not None and rel not in allow and path.name not in allow:
            continue
        if indexed_targets and not _is_linked(path, rel, indexed_targets):
            issues.append(
                {
                    "code": "orphan",
                    "path": rel,
                    "message": "not linked from wiki/index.md",
                }
            )
        issues.extend(_one_page_issues(path, rel, rules))
    return issues


def outputs_overlap_issues(vault: Path) -> list[Issue]:
    issues: list[Issue] = []
    outputs = vault / OUTPUTS_DIR
    if outputs.is_dir():
        wiki_names = {p.name for p in _wiki_md_files(vault / WIKI)}
        for op in outputs.rglob(MARKDOWN_GLOB):
            if op.name in wiki_names and op.name not in SCHEMA_EXEMPT_NAMES:
                issues.append(
                    {
                        "code": "outputs_overlap",
                        "path": op.relative_to(vault).as_posix(),
                        "message": f"draft name overlaps wiki/{op.name}",
                    }
                )
    return issues


def claim_issues(
    vault: Path, compile_cfg: dict[str, Any], only_pages: list[str] | None
) -> list[Issue]:
    """Refresh the claims index and, when configured, report uncited claims."""
    extract_claims = bool(compile_cfg.get("extract_claims", True))
    fail_uncited = bool(compile_cfg.get("fail_on_uncited_claims", False))
    if not (extract_claims or fail_uncited):
        return []
    from lib.claims import (
        extract_vault_claims,
        uncited_claim_issues,
        write_claims_index,
    )

    claims = extract_vault_claims(vault, only_pages=only_pages)
    if extract_claims:
        write_claims_index(vault, claims, only_pages=only_pages)
    return uncited_claim_issues(claims) if fail_uncited else []


def missing_tag_pages(vault: Path) -> list[str]:
    """Tags with no wiki page of the same name."""
    coverage_missing: list[str] = []
    tags_path = vault / "raw" / TAGS_INDEX_FILE
    if not tags_path.is_file():
        return coverage_missing
    try:
        tags_data = json.loads(tags_path.read_text(encoding=UTF8))
    except (OSError, json.JSONDecodeError):
        tags_data = {}
    if isinstance(tags_data, dict):
        wiki_stems = {p.stem.lower() for p in _wiki_md_files(vault / WIKI)}
        for tag in sorted(tags_data.keys()):
            t = str(tag).strip().lower().replace(" ", "-")
            if t and t not in wiki_stems:
                coverage_missing.append(str(tag))
    return coverage_missing

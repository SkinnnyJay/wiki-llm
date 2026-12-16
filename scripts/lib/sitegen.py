"""Build wiki-data.json and copy static site into wiki/.og/."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from lib.choices import FILE, SITE
from lib.config_keys import ENABLED, PERSONA, VIEWER
from lib.fields import META, NAME, TITLE
from lib.layout import GIT_DIR, MARKDOWN_GLOB, TEMPLATES_DIR, WIKI
from lib.paths import plugin_root
from lib.text_formats import DECODE_REPLACE, DEFAULT_PERSONA_NAME, UTF8

WIKILINK = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
MDLINK = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")


def _simple_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Minimal YAML frontmatter without PyYAML dependency."""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    raw = text[3:end].strip().splitlines()
    fm: dict[str, Any] = {}
    for line in raw:
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip().strip('"').strip("'")
    body = text[end + 4 :].lstrip("\n")
    return fm, body


def _title(fm: dict[str, Any], body: str, rel: str) -> str:
    if fm.get(TITLE):
        return str(fm[TITLE])
    m = re.search(r"^#\s+(.+)$", body, re.MULTILINE)
    if m:
        return m.group(1).strip()
    return Path(rel).stem


def collect_wiki(vault: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    wiki = vault / WIKI
    if not wiki.is_dir():
        return {"nodes": [], "edges": [], "ledger": []}
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    for path in sorted(wiki.rglob(MARKDOWN_GLOB)):
        if ".og" in path.parts:
            continue
        rel = path.relative_to(wiki).as_posix()
        text = path.read_text(encoding=UTF8, errors=DECODE_REPLACE)
        fm, body = _simple_frontmatter(text)
        title = _title(fm, body, rel)
        node_id = rel
        nodes.append(
            {
                "id": node_id,
                "path": rel,
                "title": title,
                "markdown": text,
            }
        )
        for m in WIKILINK.finditer(body):
            target = m.group(1).strip()
            tgt = target if target.endswith(".md") else f"{target}.md"
            edges.append({"source": node_id, "target": tgt, "kind": "wikilink"})
        for m in MDLINK.finditer(body):
            href = m.group(2).strip()
            if href.endswith(".md") and not href.startswith("http"):
                edges.append({"source": node_id, "target": href.lstrip("./"), "kind": "mdlink"})
    return {"nodes": nodes, "edges": edges, "ledger": []}


def wiki_data_meta(vault: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    viewer = cfg.get(VIEWER) or {}
    persona = cfg.get(PERSONA) or {}
    labels = viewer.get("folder_labels")
    return {
        "vaultAbsolutePath": str(vault.resolve()),
        "openFileScheme": viewer.get("open_file_scheme") or FILE,
        "folderLabels": labels if isinstance(labels, dict) else {},
        "personaName": str(persona.get(NAME) or DEFAULT_PERSONA_NAME),
    }


def site_is_stale(vault: Path) -> bool:
    """Return True if any wiki/*.md is newer than wiki/.og/wiki-data.json."""
    data_json = vault / WIKI / ".og" / "wiki-data.json"
    if not data_json.exists():
        return True
    ref_mtime = data_json.stat().st_mtime
    wiki = vault / WIKI
    if not wiki.is_dir():
        return False
    for md in wiki.rglob(MARKDOWN_GLOB):
        if ".og" in md.parts:
            continue
        if md.stat().st_mtime > ref_mtime:
            return True
    return False


def build_site(vault: Path, cfg: dict[str, Any]) -> Path:
    viewer = cfg.get(VIEWER) or {}
    if viewer.get(ENABLED) is False:
        print("viewer.enabled is false; skipping build-site.")
        return vault / WIKI / ".og"
    og = vault / WIKI / ".og"
    og.mkdir(parents=True, exist_ok=True)
    data = collect_wiki(vault, cfg)
    data[META] = wiki_data_meta(vault, cfg)
    git_cfg = cfg.get("git") or {}
    if git_cfg.get(ENABLED) and (vault / GIT_DIR).is_dir():
        try:
            from lib import git as vgit

            commits = vgit.git_log_json(vault, cfg, n=15)
            data["ledger"] = commits
        except Exception:
            data["ledger"] = []
    (og / "wiki-data.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding=UTF8
    )
    tpl = plugin_root() / TEMPLATES_DIR / SITE
    if tpl.is_dir():
        for f in tpl.iterdir():
            if f.name == "README.md" or not f.is_file():
                continue
            dest = og / f.name
            shutil.copy2(f, dest)
    return og

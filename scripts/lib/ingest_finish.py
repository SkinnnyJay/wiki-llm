"""Shared post-ingest pipeline: merged frontmatter write, dedup, tagging, security, git."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ingest import security as secscan
from ingest.dedup import (
    check_duplicate,
    content_hash,
    register_hash,
    strip_llm_wiki_keys,
)
from ingest.tagger import detect_tags, merge_tags, register_tags

from lib import git as vgit
from lib.choices import INGEST, INGEST_PHASE
from lib.config_keys import ENABLED, KNOWLEDGE_GRAPH, SNAPSHOT_MESSAGE_PREFIX
from lib.hooks import maybe_play_sound
from lib.text_formats import DECODE_REPLACE, UTF8


def _build_llm_wiki_frontmatter(
    security: dict[str, Any] | None,
    tags: list[str] | None,
    tags_source: str | None,
    hash_str: str | None,
) -> str:
    """Render the merged ``llm_wiki_*`` block, emitting only stages that actually ran.

    ``None`` means the stage did not run, so no key is emitted: unscanned content
    must never be stamped as scanned and clean.
    """
    lines: list[str] = []
    if security is not None:
        lines.extend(
            [
                "llm_wiki_security:",
                f"  prompt_injection: {security['prompt_injection']!r}",
                f"  signals: {json.dumps(security['signals'])}",
            ]
        )
    if tags is not None:
        lines.append(f"llm_wiki_tags: {json.dumps(tags)}")
        lines.append(f"llm_wiki_tags_source: {tags_source!r}")
    if hash_str is not None:
        lines.append(f"llm_wiki_content_hash: {hash_str}")
    if not lines:
        return ""
    return "---\n" + "\n".join(lines) + "\n---\n\n"


def _inject_merged_frontmatter(clean_body: str, fm_block: str) -> str:
    """Prepend merged llm_wiki frontmatter, preserving any existing author frontmatter.

    The ``llm_wiki_*`` keys are merged *into* an existing block: a second ``---``
    block would be read as body by frontmatter parsers.
    """
    if not fm_block:
        return clean_body
    if clean_body.startswith("---\n"):
        end = clean_body.find("\n---", 3)
        if end != -1:
            return clean_body[:end] + "\n" + _frontmatter_lines(fm_block) + clean_body[end:]
    return fm_block + clean_body


def _frontmatter_lines(fm_block: str) -> str:
    """The body of a rendered ``---`` block, without its delimiters."""
    inner = fm_block.strip()
    if inner.startswith("---"):
        inner = inner[3:]
    if inner.endswith("---"):
        inner = inner[:-3]
    return inner.strip("\n")


@dataclass(frozen=True)
class PostIngestOptions:
    """Keyword options accepted by ``post_ingest``."""

    force: bool = False
    force_security: bool = False
    suppress_sound: bool = False
    commit_body: str | None = None
    manual_tags: list[str] | None = None


def _blocked_as_duplicate(
    vault: Path,
    dedup_cfg: dict[str, Any],
    output_path: Path,
    hash_str: str,
    *,
    force: bool,
) -> bool:
    """Report a duplicate; remove the file and return True when config blocks it."""
    dupes = check_duplicate(vault, hash_str)
    dupes = [p for p in dupes if p != output_path]
    if not dupes:
        return False
    print(f"DEDUP: duplicate content detected — matches {dupes[0]}")
    if not dedup_cfg.get("block_on_duplicate") or force:
        return False
    output_path.unlink(missing_ok=True)
    print(
        "Blocked (ingestion_dedup.block_on_duplicate). Use --force to override.",
        file=sys.stderr,
    )
    return True


def _security_stage(
    sec_cfg: dict[str, Any],
    clean_body: str,
    output_path: Path,
    *,
    force: bool,
) -> tuple[bool, dict[str, Any] | None]:
    """Scan the body. Returns (blocked, result to stamp into frontmatter)."""
    scan = secscan.scan_text(clean_body)
    security_result = scan.to_dict()
    if scan.prompt_injection == "suspected":
        print(
            "SECURITY: prompt_injection suspected — signals:",
            ", ".join(scan.signals),
        )
        if sec_cfg.get("llm_triage"):
            print(
                "ingestion_security.llm_triage is on — review before merging.",
                file=sys.stderr,
            )
        if sec_cfg.get("block_on_suspected") and not force:
            print(
                "Blocked (ingestion_security.block_on_suspected). Use --force to override.",
                file=sys.stderr,
            )
            return True, None
    if not sec_cfg.get("log_to_raw_frontmatter", True):
        secscan.write_sidecar(output_path, scan)
        return False, None
    return False, security_result


def _tagging_stage(
    cfg: dict[str, Any],
    tag_cfg: dict[str, Any],
    clean_body: str,
    tag_path: Path,
    manual_tags: list[str] | None,
) -> tuple[list[str], str]:
    """Merge heuristic, manual and optional LLM tags; return them with their source."""
    auto_result = (
        detect_tags(clean_body, tag_path, cfg) if tag_cfg.get("auto_detect", True) else None
    )
    auto_tags = auto_result.tags if auto_result else []
    llm_tags: list[str] = []
    if tag_cfg.get("llm_detect", False):
        from ingest.tagger import LlmTaggingUnavailable, detect_tags_llm

        try:
            llm_tags = detect_tags_llm(clean_body, cfg)
        except LlmTaggingUnavailable as exc:
            print(f"TAGGING: {exc}", file=sys.stderr)
    merged = merge_tags(
        auto=auto_tags,
        manual=manual_tags or [],
        llm=llm_tags,
    )
    return merged.tags, merged.source


def _git_snapshot_stage(
    vault: Path, cfg: dict[str, Any], output_path: Path, commit_body: str | None
) -> None:
    if not cfg.get("git", {}).get("snapshot_after_ingest"):
        return
    try:
        prefix = cfg.get("git", {}).get(SNAPSHOT_MESSAGE_PREFIX) or INGEST_PHASE
        subject = f"{prefix} {output_path.name}"
        msg = f"{subject}\n\n{commit_body}" if commit_body else subject
        print(vgit.git_snapshot(vault, cfg, msg).message)
    except (vgit.GitDisabledError, vgit.GitRepoMissingError):
        pass
    except Exception as e:
        print("git snapshot:", e, file=sys.stderr)


def _kg_update_stage(vault: Path, cfg: dict[str, Any]) -> None:
    kg_cfg = cfg.get(KNOWLEDGE_GRAPH) or {}
    if not (kg_cfg.get(ENABLED, True) and kg_cfg.get("auto_update_on_ingest", True)):
        return
    try:
        from lib.knowledge_graph import get_kg_backend

        kg = get_kg_backend(vault, cfg)
        summary = kg.rebuild(vault)
        print(f"KG: auto-update — added {summary.get('added', 0)} triple(s)")
    except Exception as e:
        print(f"KG: auto-update skipped: {e}", file=sys.stderr)


def _vault_relative(path: Path, vault: Path) -> Path:
    try:
        return path.relative_to(vault)
    except ValueError:
        return path


def post_ingest(vault: Path, cfg: dict[str, Any], output_path: Path, **options: Any) -> int:
    """
    Single-pass merged frontmatter pipeline. Returns shell exit code (0, 1, or 2).
    ``options`` are the ``PostIngestOptions`` fields.

    Pipeline:
      1. Read file → clean_body (strip existing llm_wiki_* keys)
      2. Hash clean_body
      3. Dedup check
      4. Security scan
      5. Tag detection
      6. Build + write merged frontmatter (one write)
      7. register_hash, register_tags
      8. Git snapshot
    """
    opts = PostIngestOptions(**options)
    raw_text = output_path.read_text(encoding=UTF8, errors=DECODE_REPLACE)
    clean_body = strip_llm_wiki_keys(raw_text)

    sec_cfg = cfg.get("ingestion_security") or {}
    dedup_cfg = cfg.get("ingestion_dedup") or {}
    tag_cfg = cfg.get("ingestion_tagging") or {}
    hash_str: str | None = None
    if dedup_cfg.get(ENABLED, True):
        hash_str = content_hash(clean_body)

    if hash_str and _blocked_as_duplicate(
        vault, dedup_cfg, output_path, hash_str, force=opts.force
    ):
        return 2

    security_result: dict[str, Any] | None = None
    if opts.force_security or sec_cfg.get(ENABLED, False):
        blocked, security_result = _security_stage(
            sec_cfg, clean_body, output_path, force=opts.force
        )
        if blocked:
            return 2

    tags: list[str] | None = None
    tags_source: str | None = None
    if tag_cfg.get(ENABLED, True):
        tag_path = _vault_relative(output_path, vault)
        tags, tags_source = _tagging_stage(cfg, tag_cfg, clean_body, tag_path, opts.manual_tags)

    fm_block = _build_llm_wiki_frontmatter(security_result, tags, tags_source, hash_str)
    new_text = _inject_merged_frontmatter(clean_body, fm_block)
    output_path.write_text(new_text, encoding=UTF8)

    if hash_str:
        register_hash(vault, hash_str, output_path)
    if tags:
        register_tags(vault, tags, output_path)

    _git_snapshot_stage(vault, cfg, output_path, opts.commit_body)
    if not opts.suppress_sound:
        maybe_play_sound(cfg, INGEST)
    _kg_update_stage(vault, cfg)
    return 0

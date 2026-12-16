"""`llm-wiki raw`: validate, record, finish and re-index files under raw/."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from lib import fields
from lib import git as vgit
from lib.config_loader import load_config
from lib.paths import resolve_vault
from lib.raw_markdown import append_preparation_log, raw_file_path
from lib.raw_validate import normalize_raw_relpath, validate_raw_file_result

from cli import keys, words
from cli.arguments import RawFinishArgs, RawRecordArgs, RawValidateArgs, VaultArgs


def _raw_validate_run(vault: Path, rel: str, autofix: bool) -> tuple[bool, Path, list[str]]:
    """
    Validate one file under raw/. If autofix, apply deterministic fixes first.
    Returns (ok, absolute_path, autofix_descriptions).
    """
    cfg = load_config(vault)
    r = validate_raw_file_result(vault, cfg, rel, autofix=autofix)
    error = r[keys.ERROR]
    if error:
        print(error, file=sys.stderr)
        p = r["path_obj"]
        if p is None:
            return False, vault / "raw" / rel.replace("\\", "/"), []
        return False, p, []
    path = r["path_obj"]
    assert path is not None
    if r.get(fields.SKIPPED):
        print("OK (skipped — session memory)", path.relative_to(vault))
        return True, path, []
    applied = r["autofix_applied"]
    if applied:
        print("Autofix:", *applied, sep="\n  - ")
    issues = r[keys.ISSUES]
    if issues:
        print("Issues:", *issues, sep="\n  - ", file=sys.stderr)
        return False, path, applied
    print("OK", path.relative_to(vault))
    return True, path, applied


def cmd_raw_validate(args: argparse.Namespace) -> int:
    options = RawValidateArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    rel = normalize_raw_relpath(options.path)
    ok, _, _ = _raw_validate_run(vault, rel, options.autofix)
    return 0 if ok else 1


def cmd_raw_finish(args: argparse.Namespace) -> int:
    """
    Autofix (optional) + validate + preparation log + optional git snapshot (--phase prepare).
    LLM formatting must be done in the editor/chat before running finish.
    """
    options = RawFinishArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    rel = normalize_raw_relpath(options.path)
    ok, path, applied = _raw_validate_run(vault, rel, options.autofix)
    if not ok:
        print(
            (
                "raw finish: fix structural issues or edit the file (e.g. wiki-raw-prepare), "
                "then retry."
            ),
            file=sys.stderr,
        )
        return 1
    rac = options.record_action
    if rac is None:
        rac = words.AUTOFIXED if applied else words.VALIDATED
    goal = options.goal or options.message
    log = append_preparation_log(
        vault,
        rel_path=rel,
        goal=goal,
        action=rac,
        notes=options.notes or "",
    )
    print(f"Logged → {log.relative_to(vault)}")
    if options.skip_git:
        return 0
    if not cfg.get("git", {}).get(keys.ENABLED):
        print(
            "Vault git disabled — skipped commit. Enable git.enabled, then re-run or: "
            'llm-wiki git snapshot -m "…" --phase prepare',
        )
        return 0
    pfx = vgit.prefix_for_phase(cfg, "prepare") or "[prepare]"
    msg = f"{pfx} {options.message}".strip()
    snap = vgit.git_snapshot(vault, cfg, msg)
    print(snap.message, file=sys.stdout if snap.ok else sys.stderr)
    return 0 if snap.ok else 1


def cmd_raw_record(args: argparse.Namespace) -> int:
    options = RawRecordArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    rel = normalize_raw_relpath(options.path)
    p = raw_file_path(vault, rel)
    if not p.is_file():
        print(f"Warning: no file at {p} (record still appended)", file=sys.stderr)
    log = append_preparation_log(
        vault,
        rel_path=rel,
        goal=options.goal,
        action=options.action,
        notes=options.notes or "",
    )
    print(f"Logged → {log.relative_to(vault)}")
    return 0


def cmd_raw_rebuild_index(args: argparse.Namespace) -> int:
    from ingest.dedup import rebuild_index
    from ingest.tagger import rebuild_tag_index

    options = VaultArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    h = rebuild_index(vault)
    t = rebuild_tag_index(vault)
    print(f"Rebuilt: {h} hashes, {t} tag entries")
    return 0

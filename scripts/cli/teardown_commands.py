"""`llm-wiki teardown`: remove generated artifacts, or the whole vault."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import lib.background_service as bgsvc
from lib import config_keys
from lib.config_loader import load_config, resolve_storage_path
from lib.layout import CONFIG_FILE
from lib.paths import resolve_vault
from lib.text_formats import UTF8

from cli import defaults
from cli.arguments import TeardownArgs
from cli.output import report_removed
from cli.viewer_service import VIEWER_KIND, cmd_stop_viewer_http, viewer_dir

STORAGE_KEYS = (
    config_keys.SEARCH_DB_KEY,
    config_keys.KG_DB_KEY,
    config_keys.KG_SQLITE_DB_KEY,
    config_keys.CHROMADB_DIR_KEY,
    config_keys.METRICS_DB_KEY,
)


def _index_candidates(vault: Path, cfg: dict[str, Any]) -> list[Path]:
    return [
        vault / ".kg.json",
        vault / ".kg.sqlite3",
        vault / "raw" / ".hashes.json",
        vault / "raw" / defaults.TAGS_INDEX_NAME,
        *(resolve_storage_path(vault, cfg, key) for key in STORAGE_KEYS),
    ]


def _paths_inside_vault(vault: Path, candidates: list[Path]) -> list[Path]:
    """Keep the indexes under the vault, adding the SQLite sidecar files."""
    vault_root = vault.resolve()
    paths: list[Path] = []
    for path in candidates:
        try:
            path.resolve().relative_to(vault_root)
        except ValueError:
            print(f"Skipping index outside vault: {path}", file=sys.stderr)
            continue
        if path not in paths:
            paths.append(path)
        if path.suffix in {".sqlite3", ".db"}:
            paths.extend([Path(f"{path}-wal"), Path(f"{path}-shm")])
    return paths


def _remove_index(path: Path, dry_run: bool) -> None:
    if not path.exists():
        return
    if dry_run:
        print(f"Would remove {path}")
    elif path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
        report_removed(path)
    else:
        path.unlink(missing_ok=True)
        report_removed(path)


VAULT_DIRS = ("wiki", "raw")


def _looks_like_vault(vault: Path) -> bool:
    """A config.json naming its wiki root, next to both wiki/ and raw/ directories."""
    try:
        config = json.loads((vault / CONFIG_FILE).read_text(encoding=UTF8))
    except (OSError, ValueError):
        return False
    return (
        isinstance(config, dict)
        and isinstance(config.get(config_keys.WIKI_ROOT), str)
        and all((vault / name).is_dir() for name in VAULT_DIRS)
    )


def _purge(vault: Path, options: TeardownArgs) -> int:
    if not options.yes:
        print("Refusing --purge without --yes", file=sys.stderr)
        return 1
    if not _looks_like_vault(vault) or vault == Path(vault.anchor):
        print(f"Refusing --purge: {vault} is not a vault", file=sys.stderr)
        return 1
    for label, place in (("home directory", Path.home()), ("working directory", Path.cwd())):
        if place.resolve().is_relative_to(vault):
            print(f"Refusing --purge: {vault} contains your {label}", file=sys.stderr)
            return 1
    if options.dry_run:
        print(f"Would remove vault directory: {vault}")
        return 0
    try:
        shutil.rmtree(vault)
    except OSError as exc:
        print(f"Could not remove {vault}: {exc}", file=sys.stderr)
        return 1
    print("Removed vault directory.")
    return 0


def _remove_artifacts(vault: Path, options: TeardownArgs) -> int:
    if not options.yes:
        print("Refusing --artifacts without --yes", file=sys.stderr)
        return 1
    candidates = _index_candidates(vault, load_config(vault))
    for path in _paths_inside_vault(vault, candidates):
        _remove_index(path, options.dry_run)
    return 0


def _remove_viewer(vault: Path, dry_run: bool) -> None:
    og = viewer_dir(vault)
    if not og.is_dir():
        return
    if dry_run:
        print(f"Would remove {og}")
        return
    # Stop the viewer before removing the directory it serves.
    if bgsvc.read_record(vault, VIEWER_KIND) is not None:
        cmd_stop_viewer_http(vault)
    shutil.rmtree(og, ignore_errors=True)
    report_removed(og)


def cmd_teardown(args: argparse.Namespace) -> int:
    options = TeardownArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    if options.purge:
        return _purge(vault, options)
    if options.artifacts:
        return _remove_artifacts(vault, options)
    _remove_viewer(vault, options.dry_run)
    return 0

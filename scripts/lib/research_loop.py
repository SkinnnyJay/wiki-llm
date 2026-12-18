"""Run tasks from research-tasks.json or .yaml (CLI research-loop)."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from lib.config_keys import ENABLED, RESEARCH_LOOP
from lib.fields import SOURCE
from lib.hooks import maybe_play_sound
from lib.layout import JSON_SUFFIX
from lib.path_safety import resolve_under
from lib.research_tasks import TASK_HANDLERS, TaskContext
from lib.text_formats import UTF8


def _yaml_load(text: str, *, path: Path, explicit_suffix: bool) -> Any:
    try:
        import yaml  # type: ignore[import-untyped]
    except ImportError as e:
        msg = (
            "YAML task files require: pip install pyyaml"
            if explicit_suffix
            else f"Unrecognized tasks file {path.name}: use .json or install pyyaml for YAML."
        )
        raise SystemExit(msg) from e
    return yaml.safe_load(text)


def load_tasks_file(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding=UTF8)
    suf = path.suffix.lower()
    data: Any
    if suf == JSON_SUFFIX:
        data = json.loads(text)
    elif suf in (".yaml", ".yml"):
        data = _yaml_load(text, path=path, explicit_suffix=True)
    else:
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = _yaml_load(text, path=path, explicit_suffix=False)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise SystemExit(f"Tasks file must be a mapping at root: {path}")
    return data


def _enabled_or_listing(rcfg: dict[str, Any], *, dry_run: bool) -> bool:
    if rcfg.get(ENABLED):
        return True
    if dry_run:
        print(
            "Note: research_loop.enabled is false (dry-run listing only).",
            file=sys.stderr,
        )
        return True
    print(
        "research_loop.enabled is false in config.json — enable it or use ingest manually.",
        file=sys.stderr,
    )
    return False


def _load_task_list(path: Path) -> list[Any] | None:
    if not path.is_file():
        print(f"Missing tasks file: {path}", file=sys.stderr)
        return None
    tasks = load_tasks_file(path).get("tasks") or []
    if not isinstance(tasks, list):
        print("research-tasks: 'tasks' must be a list", file=sys.stderr)
        return None
    return tasks


def _runnable(tasks: list[Any], task_id: str | None) -> list[tuple[str, dict[str, Any]]]:
    selected = []
    for t in tasks:
        if not isinstance(t, dict) or not t.get("run"):
            continue
        tid = str(t.get("id") or "")
        if task_id and tid != task_id:
            continue
        selected.append((tid, t))
    return selected


def _run_task(ctx: TaskContext, task: dict[str, Any], tid: str, exit_code: int) -> int:
    """Run one task and return the run's updated exit code."""
    source = str(task.get(SOURCE) or "")
    handler = TASK_HANDLERS.get(source)
    if handler is None:
        print(
            f"Unknown research task source {source!r} for task {tid!r} — "
            "extend lib/research_loop.py",
            file=sys.stderr,
        )
        return 1
    try:
        exit_code = handler(ctx, task, tid) or exit_code
    except SystemExit as e:
        print(e, file=sys.stderr)
        c = e.code
        return int(c) if isinstance(c, int) else 1
    if source == "hackernews_top" and ctx.delay:
        time.sleep(ctx.delay)
    return exit_code


def _report_nothing_ran(task_id: str | None, *, dry_run: bool) -> int:
    if task_id:
        print(
            f"No runnable task with id={task_id!r} (check run: true).",
            file=sys.stderr,
        )
    else:
        print(
            "No tasks with run: true — edit research tasks file or use --dry-run.",
            file=sys.stderr,
        )
    return 1 if not dry_run else 0


def run_research_loop(
    vault: Path,
    cfg: dict[str, Any],
    *,
    task_id: str | None = None,
    dry_run: bool = False,
    force_adapter: bool = False,
) -> int:
    rcfg = cfg.get(RESEARCH_LOOP) or {}
    if not _enabled_or_listing(rcfg, dry_run=dry_run):
        return 1
    tasks_path = resolve_under(
        vault, rcfg.get("tasks_file") or "research-tasks.json", allow_absolute=False
    )
    if tasks_path is None:
        print("research_loop.tasks_file must stay inside the vault", file=sys.stderr)
        return 1
    tasks = _load_task_list(tasks_path)
    if tasks is None:
        return 1
    ctx = TaskContext(
        vault=vault,
        cfg=cfg,
        force_adapter=force_adapter,
        max_items=int(rcfg.get("max_items_per_run") or 8),
        delay=float(rcfg.get("delay_seconds_between_fetches") or 1.0),
    )
    ran = 0
    exit_code = 0
    for tid, task in _runnable(tasks, task_id):
        if dry_run:
            print(f"[dry-run] task {tid!r} source={str(task.get(SOURCE) or '')!r}")
        else:
            exit_code = _run_task(ctx, task, tid, exit_code)
        ran += 1
    if ran == 0:
        return _report_nothing_ran(task_id, dry_run=dry_run)
    if not dry_run and exit_code == 0 and ran > 0:
        maybe_play_sound(cfg, RESEARCH_LOOP)
    return exit_code

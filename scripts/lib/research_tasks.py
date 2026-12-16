"""One handler per research task ``source``; each returns a non-zero code on failure."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ingest.registry import run_ingest

from lib.ingest_finish import post_ingest


@dataclass(frozen=True)
class TaskContext:
    """Settings shared by every task in one research-loop run."""

    vault: Path
    cfg: dict
    force_adapter: bool
    max_items: int
    delay: float


@dataclass(frozen=True)
class SearchRequest:
    """What each search_multi provider is asked to fetch."""

    query: str
    count: int
    out_dir: str
    slug: str
    brave_mode: str


def _post_ingest_quiet(vault: Path, cfg: dict, path: Path, force: bool) -> int:
    return post_ingest(vault, cfg, path, force=force, force_security=False, suppress_sound=True)


def _run_task_ingest(ctx: TaskContext, adapter: str, argv: list[str]) -> int:
    result = run_ingest(ctx.vault, ctx.cfg, adapter, argv, force_adapter=ctx.force_adapter)
    print(result.message)
    return _post_ingest_quiet(ctx.vault, ctx.cfg, result.output_path, ctx.force_adapter)


_SEARCH_PROVIDERS: list[tuple[str, str]] = [
    ("brave", "BRAVE_SEARCH_API_KEY"),
    ("perplexity", "PERPLEXITY_API_KEY"),
    ("hackernews", ""),
]


def _available_search_providers(cfg: dict) -> list[str]:
    """Return provider ids that are enabled and have a key (or need no key)."""
    available = []
    integrations = cfg.get("integrations") or {}
    for pid, env_var in _SEARCH_PROVIDERS:
        slice_ = integrations.get(pid) or {}
        enabled = slice_.get("enabled", True)
        if not enabled:
            continue
        if env_var and not os.environ.get(slice_.get("api_key_env") or env_var):
            continue
        available.append(pid)
    return available


def _provider_argv(pid: str, request: SearchRequest) -> list[str] | None:
    """Ingest arguments for one search_multi provider, or None if the id is unknown."""
    if pid == "brave":
        out = f"{request.out_dir}brave_{request.brave_mode}_{request.slug}.md"
        return [
            request.query,
            "--mode",
            request.brave_mode,
            "--count",
            str(request.count),
            "--out",
            out,
        ]
    if pid == "perplexity":
        return [request.query, "--out", f"{request.out_dir}perplexity_{request.slug}.md"]
    if pid == "hackernews":
        out = f"{request.out_dir}hn_{request.slug}.md"
        return ["--limit", str(min(request.count, 10)), "--out", out]
    return None


def _run_providers(
    ingest: Callable[[str, list[str]], int],
    planned: list[tuple[str, list[str] | None]],
    delay: float,
) -> int:
    """Ingest from each provider and return the last non-zero exit code, or 0."""
    failed = 0
    for pid, argv in planned:
        if argv is None:
            print(f"  unknown provider {pid!r}", file=sys.stderr)
            failed = 1
            continue
        try:
            code = ingest(pid, argv)
            if code != 0:
                failed = code
        except SystemExit as e:
            print(f"  {pid}: {e}", file=sys.stderr)
            failed = 1
        if delay:
            time.sleep(delay)
    return failed


def _fetch_batch(
    ingest: Callable[[list[str]], int], urls: list[str], base_out: str, delay: float
) -> int:
    """Fetch each URL and return the last non-zero exit code, or 0."""
    failed = 0
    for i, u in enumerate(urls):
        code = ingest([u, "--out", f"{base_out}-{i}.md"])
        if code != 0:
            failed = code
        if delay and i < len(urls) - 1:
            time.sleep(delay)
    return failed


def _hackernews_top(ctx: TaskContext, task: dict[str, Any], tid: str) -> int:
    depth = str(task.get("depth") or "stories")
    prefix = str(task.get("output_prefix") or "research/hn")
    out = f"{prefix}-top.md"
    argv = ["--limit", str(ctx.max_items), "--depth", depth, "--out", out]
    return _run_task_ingest(ctx, "hackernews", argv)


def _fetch_urls(ctx: TaskContext, task: dict[str, Any], tid: str) -> int:
    urls = task.get("urls") or []
    if not isinstance(urls, list):
        print(f"task {tid}: urls must be a list", file=sys.stderr)
        return 1
    base_out = str(task.get("output_prefix") or "research/fetch")
    batch = [u.strip() for u in urls if isinstance(u, str) and u.strip()][: ctx.max_items]
    return _fetch_batch(
        lambda argv: _run_task_ingest(ctx, "url", argv),
        batch,
        base_out,
        ctx.delay,
    )


def _slug(query: str) -> str:
    return query.lower().replace(" ", "_")[:40]


def _brave_search(ctx: TaskContext, task: dict[str, Any], tid: str) -> int:
    query = str(task.get("query") or "")
    if not query:
        print(f"task {tid}: brave_search requires 'query'", file=sys.stderr)
        return 1
    mode = str(task.get("mode") or "llm-context")
    count = int(task.get("count") or ctx.max_items)
    prefix = str(task.get("output_prefix") or "research/brave")
    out = f"{prefix}_{mode}_{_slug(query)}.md"
    argv = [query, "--mode", mode, "--count", str(count), "--out", out]
    if task.get("freshness"):
        argv += ["--freshness", str(task["freshness"])]
    if task.get("goggles"):
        argv += ["--goggles", str(task["goggles"])]
    return _run_task_ingest(ctx, "brave", argv)


def _requested_providers(cfg: dict, raw: Any) -> list[Any] | None:
    """The task's provider ids, auto-detected when omitted; None if malformed."""
    if raw is None:
        return _available_search_providers(cfg)
    if isinstance(raw, str):
        return [raw.strip()] if raw.strip() else _available_search_providers(cfg)
    if isinstance(raw, list):
        return raw
    return None


def _search_multi(ctx: TaskContext, task: dict[str, Any], tid: str) -> int:
    query = str(task.get("query") or "")
    if not query:
        print(f"task {tid}: search_multi requires 'query'", file=sys.stderr)
        return 1
    providers = _requested_providers(ctx.cfg, task.get("providers"))
    if providers is None:
        print(
            f"task {tid}: search_multi 'providers' must be a list of ids (or omit for auto)",
            file=sys.stderr,
        )
        return 1

    count = int(task.get("count") or ctx.max_items)
    prefix = str(task.get("output_prefix") or "research/multi")
    slug = _slug(query)

    print(f"search_multi: dispatching {len(providers)} providers for: {query!r}")
    brave_mode = str(task.get("brave_mode") or "llm-context")
    request = SearchRequest(query, count, f"{prefix}/", slug, brave_mode)
    planned = [(pid, _provider_argv(pid, request)) for pid in providers]
    return _run_providers(
        lambda pid, argv: _run_task_ingest(ctx, pid, argv),
        planned,
        ctx.delay,
    )


TASK_HANDLERS: dict[str, Callable[[TaskContext, dict[str, Any], str], int]] = {
    "hackernews_top": _hackernews_top,
    "fetch_urls": _fetch_urls,
    "brave_search": _brave_search,
    "search_multi": _search_multi,
}

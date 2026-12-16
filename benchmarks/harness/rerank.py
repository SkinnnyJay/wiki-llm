"""Rerank retrieved paths with an LLM."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from benchmarks.harness.backends import _resolve_auto_invoke
from benchmarks.harness.cli_pool import PersistentCLIPool, _default_rerank_cli_argv
from benchmarks.harness.documents import read_text_or_empty, strip_frontmatter
from benchmarks.harness.fusion import DEFAULT_RRF_K, fuse_llm_rerank_with_original
from benchmarks.harness.rerank_models import API_BACKENDS, ask_api, ask_cli
from benchmarks.harness.rerank_text import (
    _excerpt_for_llm_rerank,
    _llm_rerank_prompt,
    _parse_rerank_doc_indices,
)
from benchmarks.keys import (
    DEFAULT_RERANK_MODEL,
    EXCERPT_HEAD_TAIL,
    INVOKE_ANTHROPIC_API,
    INVOKE_AUTO,
    INVOKE_CLAUDE_CLI,
    INVOKE_CODEX_CLI,
    INVOKE_CUSTOM_CLI,
)

MIN_CANDIDATES = 5
RERANK_TAG = "rerank"
DEDUP_TAG = "rerank-dedup"


@dataclass
class _RerankOptions:
    api_key: str = ""
    invoke: str = INVOKE_ANTHROPIC_API
    model: str = DEFAULT_RERANK_MODEL
    max_chars: int = 2800
    max_candidates: int = 72
    max_picks: int = 5
    excerpt_mode: str = EXCERPT_HEAD_TAIL
    cli_argv: list[str] | None = None
    cli_timeout_s: int = 180
    fuse_original_rrf: bool = False
    fuse_original_weight: float = 0.35
    fuse_rrf_k: int = DEFAULT_RRF_K
    session_dedup: bool = False
    path_to_sid: dict[str, str] | None = None
    persistent_cli_pool: PersistentCLIPool | None = None


@dataclass
class _Documents:
    """Prompt blocks, the paths behind each block, and the tag used in error messages."""

    blocks: list[str]
    groups: list[list[str]]
    tag: str


def _resolve_backend(opts: _RerankOptions) -> tuple[str, list[str] | None] | None:
    """The backend and CLI argv to use, or None when reranking cannot run."""
    invoke = (opts.invoke or INVOKE_AUTO).strip().lower()
    if invoke == INVOKE_AUTO:
        resolved = _resolve_auto_invoke(opts.api_key)
        if resolved is None:
            return None
        invoke = resolved
    if invoke in API_BACKENDS and not opts.api_key:
        return None
    cli_argv = opts.cli_argv
    if invoke in (INVOKE_CLAUDE_CLI, INVOKE_CODEX_CLI) and not cli_argv:
        cli_argv = _default_rerank_cli_argv(invoke)
    if invoke in (INVOKE_CLAUDE_CLI, INVOKE_CODEX_CLI, INVOKE_CUSTOM_CLI) and not cli_argv:
        return None
    return invoke, cli_argv


def _excerpt(vault: Path, rel: str, opts: _RerankOptions) -> str:
    raw = strip_frontmatter(read_text_or_empty(vault / rel))
    return _excerpt_for_llm_rerank(raw, opts.max_chars, mode=opts.excerpt_mode)


def _session_documents(vault: Path, paths: list[str], opts: _RerankOptions) -> _Documents:
    """One block per session, merging the excerpts of paths that share a session id."""
    path_to_sid = opts.path_to_sid or {}
    seen_sids: dict[str, int] = {}
    session_blocks: list[tuple[str, list[str]]] = []
    for rel in paths:
        sid = path_to_sid.get(rel.replace("\\", "/"), rel)
        text = _excerpt(vault, rel, opts)
        if sid in seen_sids:
            idx = seen_sids[sid]
            old_text, old_paths = session_blocks[idx]
            session_blocks[idx] = (old_text + "\n\n" + text, old_paths + [rel])
        else:
            seen_sids[sid] = len(session_blocks)
            session_blocks.append((text, [rel]))
    blocks = []
    for i, (text, block_paths) in enumerate(session_blocks):
        label = path_to_sid.get(block_paths[0].replace("\\", "/"), block_paths[0])
        blocks.append(f"Document {i + 1} (session {label}):\n{text}")
    return _Documents(blocks, [group for _, group in session_blocks], DEDUP_TAG)


def _path_documents(vault: Path, paths: list[str], opts: _RerankOptions) -> _Documents:
    blocks = [
        f"Document {i + 1} ({rel}):\n{_excerpt(vault, rel, opts)}" for i, rel in enumerate(paths)
    ]
    return _Documents(blocks, [[rel] for rel in paths], RERANK_TAG)


def _ask_model(
    prompt: str, invoke: str, cli_argv: list[str] | None, opts: _RerankOptions, tag: str
) -> str | None:
    if invoke in API_BACKENDS:
        return ask_api(invoke, prompt, api_key=opts.api_key, model=opts.model, tag=tag)
    argv = list(cli_argv or [])
    if not argv:
        return None
    return ask_cli(
        prompt,
        argv,
        timeout_s=int(opts.cli_timeout_s),
        pool=opts.persistent_cli_pool,
        report_errors=tag == RERANK_TAG,
    )


def _promote(paths: list[str], documents: _Documents, picked: list[int]) -> list[str]:
    head = [p for i in picked for p in documents.groups[i - 1]]
    seen = set(head)
    return head + [p for p in paths if p not in seen]


def _maybe_fuse(paths: list[str], reranked: list[str], opts: _RerankOptions) -> list[str]:
    if not opts.fuse_original_rrf or opts.fuse_original_weight <= 0:
        return reranked
    return fuse_llm_rerank_with_original(
        list(paths),
        reranked,
        rrf_k=int(opts.fuse_rrf_k),
        original_weight=float(opts.fuse_original_weight),
    )


def rerank_paths_llm(
    question: str,
    paths: list[str],
    vault: Path,
    **options: Any,
) -> list[str]:
    """
    Ask an LLM for up to 5 document indices (best first) among the first
    ``max_candidates`` paths.

    ``invoke``:
      - ``auto`` — try ``claude_cli``, then ``codex_cli``, then ``anthropic_api``,
        then ``openai_api``; picks the first available backend.
      - ``anthropic_api`` — Messages API (needs ``ANTHROPIC_API_KEY`` or ``api_key_env``).
        Models: e.g. ``claude-sonnet-4-6``, ``claude-opus-4-6`` (see Anthropic model docs).
      - ``openai_api`` — Chat Completions (needs ``OPENAI_API_KEY`` or ``api_key_env``).
        Models: e.g. ``gpt-5.4`` or snapshot ``gpt-5.4-2026-03-05``.
      - ``claude_cli`` / ``codex_cli`` — local CLI; prompt on stdin.
        Set ``cli_argv`` to match your installed CLI.
      - ``custom_cli`` — ``cli_argv`` required (e.g. ``["my-cli", "--prompt", "-"]``).

    ``persistent_cli_pool`` — optional :class:`PersistentCLIPool` (``claude_cli`` only)
    to reuse stream-json CLI sessions and cut subprocess startup overhead.

    Other options: ``api_key``, ``model``, ``max_chars``, ``max_candidates``,
    ``max_picks``, ``excerpt_mode``, ``cli_timeout_s``, ``fuse_original_rrf``,
    ``fuse_original_weight``, ``fuse_rrf_k``, ``session_dedup``, ``path_to_sid``.
    """
    opts = _RerankOptions(**options)
    if not paths:
        return paths
    backend = _resolve_backend(opts)
    if backend is None:
        return paths
    candidates = paths[: min(len(paths), max(MIN_CANDIDATES, opts.max_candidates))]
    build = _session_documents if opts.session_dedup and opts.path_to_sid else _path_documents
    documents = build(vault, candidates, opts)
    count = len(documents.blocks)
    prompt = _llm_rerank_prompt(
        question, count, "\n\n".join(documents.blocks), max_picks=opts.max_picks
    )
    reply = _ask_model(prompt, *backend, opts, documents.tag)
    if reply is None:
        return paths
    picked = _parse_rerank_doc_indices(reply, count, max_picks=opts.max_picks)
    if not picked:
        return paths
    return _maybe_fuse(paths, _promote(paths, documents, picked), opts)

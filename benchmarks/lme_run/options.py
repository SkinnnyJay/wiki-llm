"""Settings and per-question state shared by the stages of one LME run."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from benchmarks.bench_harness import PersistentCLIPool
from benchmarks.keys import INVOKE_CLAUDE_CLI, PERSISTENT_CLI_POOL


@dataclass
class RunOptions:
    backend: str
    compressor_name: str
    limit: int = 0
    top_k: int = 5
    reindex: bool = True


@dataclass
class Question:
    """One dataset entry and the vault built for it."""

    idx: int
    entry: dict[str, Any]
    bench_root: Path
    path_to_sid: dict[str, str]
    corpus_sids: list[str]
    sessions: list[list[dict[str, Any]]]
    question: str
    gold: set[str]
    qid: str


@dataclass
class RerankDecision:
    """Whether and how the LLM rerank runs for one question."""

    rl: dict[str, Any]
    invoke: str
    api_key: str
    env_on: bool
    can_run: bool
    want_llm: bool
    llm_invoked: bool
    adaptive_skip: bool = False
    confidence_score: float | None = None
    max_candidates_used: int = 0


@dataclass
class QuestionRun:
    """Retrieval outcome for one question; ``paths`` is replaced by a deferred rerank."""

    question: Question
    llm: RerankDecision
    paths_before_llm: list[str]
    paths: list[str]
    n_fetch: int
    deferred_parallel_rerank: bool = False


class SerialCliPool:
    """A persistent CLI pool created on first use and shared by sequential reranks."""

    def __init__(self, settings: dict[str, Any], parallel_workers: int) -> None:
        self._settings = settings
        self._parallel_workers = parallel_workers
        self._pool: PersistentCLIPool | None = None

    def get(self, invoke: str, cli_argv: list[str] | None) -> PersistentCLIPool | None:
        if not bool(self._settings.get(PERSISTENT_CLI_POOL, False)) or self._parallel_workers > 1:
            return None
        if invoke != INVOKE_CLAUDE_CLI:
            return None
        if self._pool is None:
            self._pool = PersistentCLIPool(
                int(self._settings.get("persistent_pool_size", 4)),
                invoke=invoke,
                cli_argv=cli_argv,
            )
        return self._pool

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()

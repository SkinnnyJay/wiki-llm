"""Peer memory adapter contract for LongMemEval-style benchmarks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass
class PeerHealth:
    """Whether this peer can run in the current environment."""

    ok: bool
    reason: str = ""
    detail: str = ""


@dataclass
class PeerCapabilities:
    """Static metadata for integration / rubric scoring."""

    peer_id: str
    display_name: str = ""
    python_sdk: bool = False
    http_api: bool = False
    cli: bool = False
    mcp: bool = False
    requires_network: bool = False
    license_hint: str = ""
    verbatim_ingest: bool = False
    #: Pulls in a large dependency tree. Was `peer_id == "mem0"` written twice in
    #: peer_lme.py -- peer knowledge duplicated in a file that does not own peers.
    heavy_deps: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class DimensionScores:
    """0–10 scores with provenance (plan: proxy | override | editorial | missing)."""

    data_integrity: float | None = None
    simplicity: float | None = None
    integration: float | None = None
    arch_maturity: float | None = None
    source: dict[str, str] = field(default_factory=dict)

    def overall(self) -> float | None:
        vals = [
            self.data_integrity,
            self.simplicity,
            self.integration,
            self.arch_maturity,
        ]
        present = [v for v in vals if v is not None]
        if not present:
            return None
        return round(sum(present) / len(present), 2)


@dataclass(frozen=True)
class PeerQueryResult:
    """One question's ranking, plus any per-question signal the rubric consumes.

    `ingest_and_query` returned a bare list, so mem0's data-integrity signal had
    to travel on a mutable adapter field (`_last_roundtrip_ok`) read afterwards
    through an `isinstance(adapter, Mem0PeerAdapter)` downcast in the runner. That
    field outlived the call that produced it: if the query raised before setting
    it, the error path scored the *previous* question's roundtrip.
    """

    ranked_session_ids: list[str]
    roundtrip_ok: bool | None = None


@runtime_checkable
class PeerAdapter(Protocol):
    """Ingest LME haystack text and answer with ranked session ids."""

    peer_id: str

    def health(self) -> PeerHealth:
        """Return whether the peer is runnable (deps, keys, binaries)."""
        ...

    def capabilities(self) -> PeerCapabilities:
        ...

    def ingest_and_query(
        self,
        *,
        sessions: list[list[dict[str, Any]]],
        session_ids: list[str],
        dates: list[str],
        question: str,
        n_fetch: int,
        run_idx: int,
        run_cache: Any,
    ) -> "PeerQueryResult":
        """
        Index the haystack for one LME question, then search.

        Returns the haystack_session_ids in best-first order (may be truncated),
        plus any per-question signal the rubric needs.
        """
        ...

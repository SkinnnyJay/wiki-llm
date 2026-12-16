"""Resolve peer id → adapter instance."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from benchmarks.keys import (
    BENCHMARK,
    PEER_CLAUDE_MEM,
    PEER_MEM0,
    PEER_MEMPALACE,
    PEER_SUPERMEMORY,
    PEERS,
)
from benchmarks.peers.base import PeerAdapter
from benchmarks.peers.mem0_adapter import Mem0PeerAdapter
from benchmarks.peers.stubs import (
    ExternalCmdPeerAdapter,
    UnavailablePeerAdapter,
)

KNOWN_PEERS = (
    PEER_MEM0,
    PEER_MEMPALACE,
    PEER_CLAUDE_MEM,
    PEER_SUPERMEMORY,
)

# Peers reached through a command bridge: the variable naming it, and why they are skipped.
_BRIDGED_PEERS = {
    PEER_MEMPALACE: (
        "MEMPALACE_BENCH_CMD",
        "set MEMPALACE_BENCH_CMD to a JSON stdin/stdout script",
    ),
    PEER_CLAUDE_MEM: (
        "CLAUDE_MEM_BENCH_CMD",
        "set CLAUDE_MEM_BENCH_CMD to run headless retrieval",
    ),
    PEER_SUPERMEMORY: (
        "SUPERMEMORY_BENCH_CMD",
        "set SUPERMEMORY_BENCH_CMD to a JSON stdin/stdout bridge for the Supermemory API",
    ),
}


def default_peer_cache_root(cfg: dict[str, Any]) -> Path:
    bcfg = cfg.get(BENCHMARK) or {}
    peers = bcfg.get(PEERS) or {}
    raw = peers.get("cache_dir") or "~/.cache/llm-wiki-benchmarks/peers"
    return Path(os.path.expanduser(str(raw))).resolve()


def get_peer_adapter(peer_id: str, *, cfg: dict[str, Any]) -> PeerAdapter:
    pid = str(peer_id).strip().lower().replace("_", "-")
    cache_root = default_peer_cache_root(cfg)

    if pid == PEER_MEM0:
        return Mem0PeerAdapter(cache_root=cache_root)

    if pid in _BRIDGED_PEERS:
        env_var, reason = _BRIDGED_PEERS[pid]
        if os.environ.get(env_var):
            return ExternalCmdPeerAdapter(pid, env_var=env_var)
        return UnavailablePeerAdapter(pid, reason)

    return UnavailablePeerAdapter(peer_id, f"unknown peer: {peer_id}")

"""Vault-scoped git helpers. All operations use cwd=vault; gated by config."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.choices import BUILD, BUILD_PHASE, DIFF, FLAG_SINCE, GRAPH, INGEST, INGEST_PHASE, LIFECYCLE
from lib.config_keys import ENABLED, SNAPSHOT_MESSAGE_PREFIX
from lib.fields import CONFIG, STATUS, SUBJECT
from lib.layout import CLAUDE_MD, CONFIG_FILE, GIT_DIR, RAW_PREFIX, WIKI, WIKI_PREFIX

LOG_FIELD_COUNT = 4

_LIFECYCLE_ORDER = (INGEST, "prepare", WIKI, BUILD, GRAPH, "research", CONFIG)


class GitDisabledError(RuntimeError):
    """Vault git is switched off in config."""


class GitRepoMissingError(RuntimeError):
    """Vault git is enabled but the vault has no repository yet."""


@dataclass(frozen=True)
class Snapshot:
    """Outcome of `git_snapshot`.

    Distinguishes "no repo", "nothing to commit", "committed" and a git error, so a
    failed commit is not reported as success.
    """

    committed: bool
    nothing_to_commit: bool
    message: str

    @property
    def ok(self) -> bool:
        """Nothing-to-commit is a normal outcome (a hook firing twice)."""
        return self.committed or self.nothing_to_commit


def _require_git(cfg: dict[str, Any]) -> None:
    if not cfg.get("git", {}).get(ENABLED):
        raise GitDisabledError(
            "Vault git is disabled in llm-wiki/config.json (git.enabled: false)."
        )


def has_repo(vault: Path) -> bool:
    """Single answer to "is there a repository here"."""
    return (vault / GIT_DIR).exists()


def _run(vault: Path, args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(vault), *args],
        capture_output=True,
        text=True,
        check=check,
    )


def _has_no_commits(vault: Path) -> bool:
    """True for an unborn HEAD, where ``git log`` exits 128.

    ``rev-parse -q`` exits 1 for that and 128 for a broken repository.
    """
    return _run(vault, ["rev-parse", "--verify", "-q", "HEAD"], check=False).returncode == 1


def git_init(vault: Path, cfg: dict[str, Any]) -> str:
    _require_git(cfg)
    if (vault / GIT_DIR).exists():
        return "Git already initialized in vault."
    _run(vault, ["init"], check=True)
    return "Initialized git repository in vault."


def git_status(vault: Path, cfg: dict[str, Any]) -> str:
    _require_git(cfg)
    if not (vault / GIT_DIR).exists():
        return "No .git in vault. Run: llm-wiki git init"
    p = _run(vault, [STATUS, "--short"], check=True)
    return p.stdout or "(clean)"


def git_log(
    vault: Path,
    cfg: dict[str, Any],
    n: int = 20,
    since: str | None = None,
    grep: str | None = None,
) -> str:
    _require_git(cfg)
    if not (vault / GIT_DIR).exists():
        return "No .git in vault."
    if _has_no_commits(vault):
        return "No commits yet."
    args = ["log", f"-n{n}", "--oneline", "--decorate"]
    if since:
        args.extend([FLAG_SINCE, since])
    if grep:
        args.extend(["--grep", grep])
    p = _run(vault, args, check=True)
    return p.stdout


def lifecycle_prefixes(cfg: dict[str, Any]) -> list[tuple[str, str]]:
    """Return (phase_id, prefix_substring) for classifying commit subjects. Ingest uses
    snapshot_message_prefix if phase missing."""
    g = cfg.get("git") or {}
    raw = ((g.get(LIFECYCLE) or {}).get("phases")) or {}
    out: list[tuple[str, str]] = []
    if isinstance(raw, dict):
        for pid in _LIFECYCLE_ORDER:
            p = raw.get(pid)
            if p:
                out.append((pid, str(p)))
        for pid, p in raw.items():
            if pid not in _LIFECYCLE_ORDER and p:
                out.append((pid, str(p)))
    if not out:
        out = [
            (INGEST, g.get(SNAPSHOT_MESSAGE_PREFIX) or INGEST_PHASE),
            (WIKI, "[wiki]"),
            (BUILD, BUILD_PHASE),
            (GRAPH, "[graph]"),
            ("research", "[research]"),
            (CONFIG, "[config]"),
        ]
    else:
        has_ingest = any(x[0] == INGEST for x in out)
        if not has_ingest:
            out.insert(0, (INGEST, g.get(SNAPSHOT_MESSAGE_PREFIX) or INGEST_PHASE))
    return out


def classify_lifecycle_subject(subject: str, cfg: dict[str, Any]) -> str:
    """Return phase id or 'unlabeled' if no prefix matched."""
    s = subject.strip()
    for pid, prefix in lifecycle_prefixes(cfg):
        if prefix and s.startswith(prefix):
            return pid
    return "unlabeled"


def git_lifecycle_audit(
    vault: Path,
    cfg: dict[str, Any],
    *,
    n: int = 40,
    phase: str | None = None,
    since: str | None = None,
) -> list[dict[str, str]]:
    """Recent commits with lifecycle phase for auditing flow progression."""
    fetch_n = min(500, n * 15) if phase else n
    rows = git_log_json(vault, cfg, n=fetch_n, since=since)
    enriched: list[dict[str, str]] = []
    for r in rows:
        subj = r.get(SUBJECT, "")
        pid = classify_lifecycle_subject(subj, cfg)
        if phase and pid != phase:
            continue
        enriched.append({**r, "phase": pid})
        if len(enriched) >= n:
            break
    return enriched


def prefix_for_phase(cfg: dict[str, Any], phase: str) -> str | None:
    """Message prefix for a named phase (for snapshot --phase)."""
    g = cfg.get("git") or {}
    phases = ((g.get(LIFECYCLE) or {}).get("phases")) or {}
    if isinstance(phases, dict) and phase in phases and phases[phase]:
        return str(phases[phase])
    if phase == INGEST:
        return g.get(SNAPSHOT_MESSAGE_PREFIX) or INGEST_PHASE
    return None


def git_log_json(
    vault: Path,
    cfg: dict[str, Any],
    n: int = 20,
    *,
    since: str | None = None,
) -> list[dict[str, str]]:
    _require_git(cfg)
    if not (vault / GIT_DIR).exists() or _has_no_commits(vault):
        return []
    fmt = "%H%x1f%s%x1f%an%x1f%ad"
    args = ["log", f"-n{n}", f"--pretty=format:{fmt}", "--date=short"]
    if since:
        args.extend([FLAG_SINCE, since])
    p = _run(
        vault,
        args,
        check=True,
    )
    rows: list[dict[str, str]] = []
    for line in p.stdout.strip().splitlines():
        parts = line.split("\x1f")
        if len(parts) >= LOG_FIELD_COUNT:
            rows.append(
                {
                    "hash": parts[0],
                    "subject": parts[1],
                    "author": parts[2],
                    "date": parts[3],
                }
            )
    return rows


def git_diff(vault: Path, cfg: dict[str, Any], staged: bool = False) -> str:
    _require_git(cfg)
    if not (vault / GIT_DIR).exists():
        return "No .git in vault."
    args = [DIFF]
    if staged:
        args.append("--cached")
    p = _run(vault, args, check=False)
    return p.stdout or "(no diff)"


def git_snapshot(vault: Path, cfg: dict[str, Any], message: str) -> Snapshot:
    _require_git(cfg)
    if not has_repo(vault):
        raise GitRepoMissingError("No .git in vault. Run: llm-wiki git init")
    globs = cfg.get("git", {}).get("tracked_globs") or [
        WIKI_PREFIX,
        RAW_PREFIX,
        CLAUDE_MD,
        CONFIG_FILE,
    ]
    for g in globs:
        path = vault / g.rstrip("/")
        if path.is_file() or path.is_dir():
            _run(vault, ["add", "--", g], check=False)
    p = _run(vault, ["commit", "-m", message], check=False)
    if p.returncode == 0:
        return Snapshot(committed=True, nothing_to_commit=False, message=f"Committed: {message}")
    detail = (p.stderr.strip() or p.stdout.strip() or "").strip()
    empty = "nothing to commit" in detail.lower() or "no changes added" in detail.lower()
    return Snapshot(
        committed=False,
        nothing_to_commit=empty,
        message=detail or "(nothing to commit)",
    )


def print_git_log_json(vault: Path, cfg: dict[str, Any], n: int = 20) -> None:
    print(json.dumps(git_log_json(vault, cfg, n=n), indent=2))

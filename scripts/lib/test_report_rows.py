"""Report row type and the subprocess helpers that produce rows."""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from lib.environment import PYTHONPATH_ENV
from lib.layout import SCRIPTS_DIR


@dataclass
class ReportRow:
    id: str
    category: str
    name: str
    ok: bool
    ms: float
    detail: str
    skipped: bool = False


def elapsed_ms(t0: float) -> float:
    return (time.perf_counter() - t0) * 1000


def _env_with_scripts(root: Path, base: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(base or os.environ)
    p = str(root / SCRIPTS_DIR)
    prev = env.get(PYTHONPATH_ENV, "")
    env[PYTHONPATH_ENV] = p if not prev else f"{p}{os.pathsep}{prev}"
    return env


def _run(
    argv: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: float = 120,
) -> tuple[int, str]:
    try:
        r = subprocess.run(
            argv,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as e:
        return 1, f"timeout after {timeout}s: {e}"
    except OSError as e:
        return 1, str(e)
    tail = ((r.stderr or "") + (r.stdout or ""))[-400:]
    return r.returncode, tail.strip()


@dataclass(frozen=True)
class CommandRunner:
    """Runs one command in a fixed directory and environment and times it as a row."""

    root: Path
    env: dict[str, str]

    def row(self, rid: str, category: str, name: str, argv: list[str]) -> ReportRow:
        t0 = time.perf_counter()
        code, detail = _run(argv, cwd=self.root, env=self.env)
        return ReportRow(
            rid,
            category,
            name,
            code == 0,
            elapsed_ms(t0),
            detail[:200] if code != 0 else "",
        )

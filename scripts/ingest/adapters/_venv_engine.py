"""Run a heavyweight PDF engine inside its own virtual environment.

Locates the repo root and `.venv-<engine>/bin/python`, probes the package with
`find_spec`, and shells out to a `_<engine>_subprocess.py` worker that writes
markdown and prints `__PAGES__:<n>` on stderr.

Page count is `int | None`: None means "could not determine", not zero pages.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from lib import layout

from ingest.adapters._worker_protocol import (
    OUT_FLAG,
    PAGES_MARKER,
    TEXT_ENCODING,
    UNKNOWN_PAGES,
)
from ingest.constants import DECODE_ERRORS

PAGES_RE = re.compile(rf"{PAGES_MARKER}:(\d+|{UNKNOWN_PAGES})")
PROBE_TIMEOUT_S = 10


@dataclass(frozen=True)
class VenvEngine:
    venv_dir: str
    probe_module: str
    worker_script: str
    display_name: str
    install_hint: str
    env_overrides: dict[str, str] = field(default_factory=dict)


def repo_root() -> Path | None:
    here = Path(__file__).resolve()
    for d in [here, *here.parents]:
        if (d / layout.SCRIPTS_DIR / layout.CLI_SCRIPT).is_file():
            return d
    return None


def engine_python(engine: VenvEngine) -> Path | None:
    repo = repo_root()
    if repo is None:
        return None
    for name in ("python3", "python"):
        p = repo / engine.venv_dir / "bin" / name
        if p.is_file():
            return p
    return None


def engine_env(engine: VenvEngine, extra: dict[str, str] | None = None) -> dict[str, str]:
    """Caller env (so API keys pass through) plus engine-specific defaults."""
    env = os.environ.copy()
    # Prevents an MPS index-out-of-bounds crash on macOS for large scans.
    env.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    for k, v in engine.env_overrides.items():
        env.setdefault(k, v)
    if extra:
        env.update(extra)
    return env


def engine_preflight(engine: VenvEngine) -> str | None:
    """None when the engine can run; otherwise an actionable message."""
    python = engine_python(engine)
    if python is None:
        return (
            f"{engine.display_name} requires a dedicated virtual environment at "
            f"{engine.venv_dir}/.\n{engine.install_hint}"
        )
    result = subprocess.run(
        [
            str(python),
            "-c",
            "import importlib.util, sys; "
            f"s = importlib.util.find_spec({engine.probe_module!r}); "
            "sys.exit(0 if s else 1)",
        ],
        capture_output=True,
        text=True,
        timeout=PROBE_TIMEOUT_S,
    )
    if result.returncode != 0:
        return (
            f"{engine.venv_dir} exists but {engine.probe_module} is not installed.\n"
            f"{engine.install_hint}"
        )
    return None


def parse_pages(stderr: str) -> int | None:
    """Read the worker's `__PAGES__:` line. None means "could not determine"."""
    m = PAGES_RE.search(stderr or "")
    if not m:
        return None
    return None if m.group(1) == UNKNOWN_PAGES else int(m.group(1))


def format_pages(pages: int | None) -> str:
    return UNKNOWN_PAGES if pages is None else str(pages)


def run_engine(
    engine: VenvEngine,
    pdf: Path,
    extra_argv: list[str] | None = None,
    *,
    env_extra: dict[str, str] | None = None,
) -> tuple[str, int | None]:
    """Convert `pdf` to markdown in the engine's venv. Returns (markdown, pages)."""
    python = engine_python(engine)
    if python is None:
        raise SystemExit(engine_preflight(engine) or f"{engine.display_name} unavailable")

    worker = Path(__file__).resolve().parent / engine.worker_script
    fd, tmp_name = tempfile.mkstemp(suffix=".md")
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        cmd = [
            str(python),
            str(worker),
            str(pdf),
            OUT_FLAG,
            str(tmp),
            *(extra_argv or []),
        ]
        result = subprocess.run(
            cmd, capture_output=True, text=True, env=engine_env(engine, env_extra)
        )
        if result.stderr:
            # Worker progress belongs on stderr; stdout carries adapter output.
            print(result.stderr, end="", file=sys.stderr, flush=True)
        if result.returncode != 0:
            raise SystemExit(f"{engine.display_name} conversion failed (exit {result.returncode})")
        text = tmp.read_text(encoding=TEXT_ENCODING, errors=DECODE_ERRORS)
        if not text.strip():
            raise SystemExit(f"{engine.display_name} produced no output for {pdf.name}")
        return text, parse_pages(result.stderr)
    finally:
        tmp.unlink(missing_ok=True)

"""Run a heavyweight PDF engine inside its own virtual environment.

`pdf_marker` and `pdf_mineru` each carried their own copy of this model: locate
the repo root, find `.venv-<engine>/bin/python`, probe the package with
`find_spec`, and shell out to a `_<engine>_subprocess.py` worker that writes
markdown and prints `__PAGES__:<n>` on stderr. The helpers were byte-identical
apart from two names, and the `__PAGES__` wire protocol was restated at four
sites with no definition anywhere.

Page count is `int | None` here. `pages: int` conflated "zero pages" with
"could not determine", and three of the four PDF adapters rendered that as
"0 pages via <engine>" -- a false count that also reached the git commit body.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

PAGES_MARKER = "__PAGES__"
PAGES_RE = re.compile(rf"{PAGES_MARKER}:(\d+|unknown)")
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
        if (d / "scripts" / "llm_wiki.py").is_file():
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
    # Prevents an MPS index-out-of-bounds crash on macOS for large/high-res scans.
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
    return None if m.group(1) == "unknown" else int(m.group(1))


def format_pages(pages: int | None) -> str:
    return "unknown" if pages is None else str(pages)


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
    tmp = Path(tempfile.mkstemp(suffix=".md")[1])
    try:
        cmd = [str(python), str(worker), str(pdf), "--out", str(tmp), *(extra_argv or [])]
        result = subprocess.run(
            cmd, capture_output=True, text=True, env=engine_env(engine, env_extra)
        )
        if result.stderr:
            # Worker progress belongs on stderr; stdout carries adapter output.
            print(result.stderr, end="", file=sys.stderr, flush=True)
        if result.returncode != 0:
            raise SystemExit(f"{engine.display_name} conversion failed (exit {result.returncode})")
        text = tmp.read_text(encoding="utf-8", errors="replace")
        if not text.strip():
            # A worker exiting 0 with no output used to yield a zero-byte raw
            # document reported as success.
            raise SystemExit(f"{engine.display_name} produced no output for {pdf.name}")
        return text, parse_pages(result.stderr)
    finally:
        tmp.unlink(missing_ok=True)

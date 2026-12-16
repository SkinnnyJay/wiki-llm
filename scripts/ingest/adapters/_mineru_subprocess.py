#!/usr/bin/env python3
"""MinerU PDF worker — run via .venv-mineru/bin/python, NOT via main venv.

MinerU's dependencies (torch, paddleocr, heavy ML stack) conflict with the main venv.
This script is invoked as a subprocess by pdf_mineru.py to isolate those deps.

Usage (internal — called by pdf_mineru.py):
  .venv-mineru/bin/python _mineru_subprocess.py <pdf_path> \\
    --out <output.md> [--max-pages N] [--backend pipeline|vlm|hybrid]
    [--lang <code>]
"""

from __future__ import annotations

import argparse
import glob
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _worker_protocol import (
    BACKEND_FLAG,
    DEFAULT_MINERU_BACKEND,
    LANG_FLAG,
    MAIN_MODULE,
    MAX_PAGES_FLAG,
    MINERU_BACKENDS,
    OUT_FLAG,
    TEXT_ENCODING,
    emit_markdown,
    report_pages_or_unknown,
)

PAGE_BREAK = "\n\n---\n\n"


def _arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="_mineru_subprocess")
    p.add_argument("pdf_path", type=Path)
    p.add_argument(OUT_FLAG, type=Path, default=None, help="Write final markdown here")
    p.add_argument(
        MAX_PAGES_FLAG,
        type=int,
        default=None,
        help="Process at most N pages (0-indexed end page)",
    )
    p.add_argument(
        BACKEND_FLAG,
        default=DEFAULT_MINERU_BACKEND,
        choices=list(MINERU_BACKENDS),
        help="MinerU inference backend (default: pipeline — pure CPU compatible)",
    )
    p.add_argument(
        LANG_FLAG,
        default=None,
        help="OCR language hint (e.g. 'en', 'ch'). Leave unset for auto.",
    )
    return p


def _mineru_command(args: argparse.Namespace, tmpdir: str) -> list[str]:
    command = [
        sys.executable,
        "-m",
        "mineru.cli.main",
        "-p",
        str(args.pdf_path),
        "-o",
        tmpdir,
        "-b",
        args.backend,
    ]
    if args.max_pages is not None:
        command += ["--end-page", str(args.max_pages - 1)]
    if args.lang:
        command += [LANG_FLAG, args.lang]
    return command


def _run_mineru(args: argparse.Namespace, tmpdir: str) -> None:
    command = _mineru_command(args, tmpdir)

    import subprocess

    print(
        f"  MinerU: converting {args.pdf_path.name} (backend={args.backend})…",
        file=sys.stderr,
        flush=True,
    )
    result = subprocess.run(command, capture_output=False, text=True)
    if result.returncode != 0:
        print(f"  MinerU CLI failed (exit {result.returncode})", file=sys.stderr)
        sys.exit(result.returncode)


def _largest_markdown(tmpdir: str) -> str:
    """Text of the biggest markdown file MinerU produced, ignoring underscore-prefixed ones."""
    md_files = glob.glob(os.path.join(tmpdir, "**", "*.md"), recursive=True)
    md_files = [f for f in md_files if not os.path.basename(f).startswith("_")]
    if not md_files:
        print("  MinerU: no .md output found in output directory", file=sys.stderr)
        sys.exit(1)

    md_path = max(md_files, key=lambda f: os.path.getsize(f))
    return Path(md_path).read_text(encoding=TEXT_ENCODING)


def main() -> int:
    args = _arg_parser().parse_args()

    with tempfile.TemporaryDirectory() as tmpdir:
        _run_mineru(args, tmpdir)
        text = _largest_markdown(tmpdir)

        pages = text.count(PAGE_BREAK) + 1 if PAGE_BREAK in text else 0
        if pages <= 1:
            pages = text.count("\n## ") or args.max_pages or 0
        report_pages_or_unknown(pages)
        emit_markdown(args.out, text)

    return 0


if __name__ == MAIN_MODULE:
    raise SystemExit(main())

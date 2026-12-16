"""PDF ingest adapter using Marker (Surya OCR, free/local) via .venv-marker subprocess.

Marker's dependencies (marker-pdf) conflict with the main venv's anthropic/Pillow
versions. This adapter runs the conversion in an isolated .venv-marker subprocess,
keeping the main venv clean for Vision/Claude API use.

Install:
  python3 -m venv .venv-marker
  .venv-marker/bin/pip install marker-pdf

Optional LLM enhancement (--use-llm):
  Marker v1.10+ can use an LLM (Claude, Gemini, Ollama, OpenAI) alongside Surya OCR
  to merge tables, fix inline math, and correct OCR errors. Set API keys in the
  environment (e.g. ANTHROPIC_API_KEY, GOOGLE_API_KEY, OPENAI_API_KEY) — they are
  not passed on the Marker worker argv. Example:
    llm-wiki ingest pdf-marker file.pdf --use-llm
    GOOGLE_API_KEY=... llm-wiki ingest pdf-marker file.pdf --use-llm --llm-service gemini
"""

from __future__ import annotations

import os
import sys
from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import Any, ClassVar

from ingest.adapters._common import require_file
from ingest.adapters._pdf_common import add_document_args, pdf_result, save_markdown
from ingest.adapters._venv_engine import (
    VenvEngine,
    engine_preflight,
    format_pages,
    run_engine,
)
from ingest.adapters._worker_protocol import (
    ANTHROPIC_KEY_ENV,
    CLAUDE,
    GEMINI,
    GOOGLE_KEY_ENV,
    LLM_SERVICE_FLAG,
    LLM_SERVICES,
    MARKER_BLOCK_PROMPT_ENV,
    MAX_PAGES_FLAG,
    NO_FORCE_OCR_FLAG,
    OLLAMA_MODEL_FLAG,
    OPENAI_KEY_ENV,
    OPENAI_MODEL_FLAG,
    STORE_TRUE,
    STRIP_OCR_FLAG,
    USE_LLM_FLAG,
)
from ingest.base import Adapter, AdapterMeta, IngestResult
from ingest.constants import PDF_MARKER_ADAPTER_ID

MARKER_ENGINE = VenvEngine(
    venv_dir=".venv-marker",
    probe_module="marker",
    worker_script="_marker_subprocess.py",
    display_name="PDF Marker",
    install_hint=(
        "  python3 -m venv .venv-marker\n"
        "  .venv-marker/bin/pip install marker-pdf\n"
        "Note: first run downloads ~1.5GB of Surya model weights.\n"
        "See: skills/references/ingest-pdf-marker.md"
    ),
)


def _deprecated_llm_cli_env(
    *,
    claude_api_key: str | None,
    gemini_api_key: str | None,
    openai_api_key: str | None,
) -> dict[str, str]:
    """Env additions for deprecated --*-api-key flags (with stderr warnings)."""
    env: dict[str, str] = {}
    if claude_api_key:
        print(
            "pdf-marker: --claude-api-key is deprecated; use ANTHROPIC_API_KEY "
            "(value is set in the subprocess environment only, not argv).",
            file=sys.stderr,
        )
        env[ANTHROPIC_KEY_ENV] = claude_api_key
    if gemini_api_key:
        print(
            "pdf-marker: --gemini-api-key is deprecated; use GOOGLE_API_KEY or GEMINI_API_KEY.",
            file=sys.stderr,
        )
        env[GOOGLE_KEY_ENV] = gemini_api_key
    if openai_api_key:
        print(
            "pdf-marker: --openai-api-key is deprecated; use OPENAI_API_KEY.",
            file=sys.stderr,
        )
        env[OPENAI_KEY_ENV] = openai_api_key
    return env


def pdf_marker_preflight() -> str | None:
    """Return an error message if .venv-marker is missing or marker-pdf absent."""
    return engine_preflight(MARKER_ENGINE)


def _marker_pdf_to_markdown(
    pdf_path: Path, ns: Namespace, llm_service: str | None
) -> tuple[str, int | None]:
    """Convert PDF to markdown via .venv-marker subprocess. Returns (text, pages)."""
    argv: list[str] = []
    if ns.max_pages is not None:
        argv += [MAX_PAGES_FLAG, str(ns.max_pages)]
    if ns.no_force_ocr:
        argv.append(NO_FORCE_OCR_FLAG)
    if ns.strip_existing_ocr:
        argv.append(STRIP_OCR_FLAG)

    env_extra: dict[str, str] = {}
    if ns.use_llm:
        argv.append(USE_LLM_FLAG)
        if llm_service:
            argv += [LLM_SERVICE_FLAG, llm_service]
        if ns.ollama_model:
            argv += [OLLAMA_MODEL_FLAG, ns.ollama_model]
        if ns.openai_model:
            argv += [OPENAI_MODEL_FLAG, ns.openai_model]
        env_extra = _deprecated_llm_cli_env(
            claude_api_key=ns.claude_api_key,
            gemini_api_key=ns.gemini_api_key,
            openai_api_key=ns.openai_api_key,
        )
        if ns.block_correction_prompt:
            env_extra[MARKER_BLOCK_PROMPT_ENV] = ns.block_correction_prompt

    return run_engine(MARKER_ENGINE, pdf_path, argv, env_extra=env_extra)


def _llm_service(ns: Namespace) -> str | None:
    """The requested LLM service, else the one the available API key implies."""
    if not ns.use_llm or ns.llm_service:
        return ns.llm_service
    if ns.claude_api_key or os.environ.get(ANTHROPIC_KEY_ENV):
        return CLAUDE
    if os.environ.get(GOOGLE_KEY_ENV):
        return GEMINI
    return ns.llm_service


def _add_ocr_args(p: ArgumentParser) -> None:
    p.add_argument(
        MAX_PAGES_FLAG,
        type=int,
        default=None,
        metavar="N",
        help="Process at most N pages",
    )
    p.add_argument(
        NO_FORCE_OCR_FLAG,
        action=STORE_TRUE,
        help="Skip --force_ocr (let Marker decide per page)",
    )
    p.add_argument(
        STRIP_OCR_FLAG,
        action=STORE_TRUE,
        help="Remove existing OCR text and re-OCR with Surya (useful for bad embedded text)",
    )


def _add_llm_args(p: ArgumentParser) -> None:
    p.add_argument(
        USE_LLM_FLAG,
        action=STORE_TRUE,
        help=(
            "Use an LLM alongside Surya to merge tables, fix inline math, and correct "
            "OCR errors. Significantly improves accuracy on complex layouts."
        ),
    )
    p.add_argument(
        LLM_SERVICE_FLAG,
        default=None,
        choices=list(LLM_SERVICES),
        help="LLM backend for --use-llm (default: claude if ANTHROPIC_API_KEY is set)",
    )
    p.add_argument(
        "--claude-api-key",
        default=None,
        help="Deprecated: set ANTHROPIC_API_KEY instead (injected into subprocess env only).",
    )
    p.add_argument(
        "--gemini-api-key",
        default=None,
        help="Deprecated: set GOOGLE_API_KEY or GEMINI_API_KEY instead (injected into env only).",
    )
    p.add_argument(OLLAMA_MODEL_FLAG, default=None, help="Ollama model name")
    p.add_argument(
        "--openai-api-key",
        default=None,
        help="Deprecated: set OPENAI_API_KEY instead (injected into subprocess env only).",
    )
    p.add_argument(OPENAI_MODEL_FLAG, default=None, help="OpenAI model name")
    p.add_argument(
        "--block-correction-prompt",
        default=None,
        metavar="PROMPT",
        help=(
            "Custom LLM prompt for output correction (requires --use-llm); passed via env, "
            "not argv."
        ),
    )


def _arg_parser() -> ArgumentParser:
    p = ArgumentParser(
        prog="llm-wiki ingest pdf-marker",
        description="Convert a PDF to markdown using Marker/Surya OCR (free, local).",
    )
    add_document_args(p)
    _add_ocr_args(p)
    _add_llm_args(p)
    return p


class PdfMarkerAdapter(Adapter):
    id: ClassVar[str] = PDF_MARKER_ADAPTER_ID
    label: ClassVar[str] = "PDF → markdown via Marker/Surya OCR (free, local; optional LLM boost)"

    META: ClassVar[AdapterMeta] = AdapterMeta(
        setup_hint=(
            "python3 -m venv .venv-marker && .venv-marker/bin/pip install marker-pdf  |  "
            "See skills/references/ingest-pdf-marker.md"
        ),
        requires=("marker-pdf (isolated .venv-marker)",),
        notes=(
            "Downloads ~1.5GB model weights on first run. No API key needed for basic OCR. "
            "Pass --use-llm to enable LLM-enhanced accuracy (Claude by default)."
        ),
    )

    @classmethod
    def setup_checks(cls, cfg_slice: dict[str, Any]) -> list[str]:
        err = pdf_marker_preflight()
        return [err] if err else []

    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        ns = _arg_parser().parse_args(argv)

        err = pdf_marker_preflight()
        if err:
            raise SystemExit(err)

        path = require_file(ns.path)
        llm_service = _llm_service(ns)
        md, pages = _marker_pdf_to_markdown(path, ns, llm_service)
        dest = save_markdown(vault, path, ns.out, md)

        llm_note = f", LLM={llm_service}" if ns.use_llm else ""
        return pdf_result(
            vault,
            dest,
            source=path,
            pages=format_pages(pages),
            via=f"Marker/Surya{llm_note}",
            details=[
                "Adapter: pdf-marker (Surya OCR, .venv-marker subprocess)",
                f"Force OCR: {not ns.no_force_ocr}",
                f"Strip existing OCR: {ns.strip_existing_ocr}",
                f"LLM boost: {ns.use_llm}{f' ({llm_service})' if ns.use_llm else ''}",
            ],
        )

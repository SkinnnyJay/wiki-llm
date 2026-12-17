"""PDF ingest adapter using Microsoft MarkItDown (lightweight, MIT, no ML models).

MarkItDown uses pdfminer.six for text extraction from digital PDFs. It is extremely
fast and needs no ML models, but
it does NOT run OCR — it only extracts text that is already embedded in the PDF.

Best for:
  - Digital/born-digital PDFs with embedded text
  - Office documents (Word, Excel, PowerPoint) also supported via `markitdown[all]`
  - Quick bulk processing where speed matters more than perfection

Not good for:
  - Scanned PDFs (no embedded text) — use pdf-vision or pdf-marker instead
  - Complex table layouts — use pdf-vision or pdf-marker instead

Install:
  pip install 'markitdown[pdf]'

Optional LLM image description (for PDFs with embedded images):
  pip install openai
  See: https://github.com/microsoft/markitdown
"""

from __future__ import annotations

import os
from argparse import ArgumentParser
from pathlib import Path
from typing import Any, ClassVar

from ingest.adapters._common import ANTHROPIC_SDK, require_file
from ingest.adapters._pdf_common import Conversion, add_document_args, pdf_result, save_markdown
from ingest.adapters._venv_engine import format_pages
from ingest.adapters._worker_protocol import (
    ANTHROPIC_KEY_ENV,
    LLM_SERVICE_FLAG,
    OPENAI,
    OPENAI_KEY_ENV,
)
from ingest.base import Adapter, AdapterMeta, IngestResult


def pdf_markitdown_preflight() -> str | None:
    """Return an error message if markitdown or pdfminer is not installed."""
    try:
        import markitdown  # noqa: F401 - availability probe
    except ImportError:
        return (
            "MarkItDown is not installed.\n"
            "  pip install 'markitdown[pdf]'\n"
            "See: https://github.com/microsoft/markitdown"
        )
    try:
        import pdfminer  # noqa: F401 - availability probe
    except ImportError:
        return (
            "pdfminer.six is not installed (required for PDF support).\n"
            "  pip install 'markitdown[pdf]'\n"
            "See: https://github.com/microsoft/markitdown"
        )
    return None


def _markitdown_pdf_to_markdown(
    pdf_path: Path,
    *,
    llm_client: Any = None,
    llm_model: str | None = None,
    llm_prompt: str | None = None,
) -> tuple[str, int]:
    """Convert PDF to markdown via MarkItDown. Returns (text, pages)."""
    from markitdown import MarkItDown

    kwargs: dict[str, Any] = {}
    if llm_client is not None:
        kwargs["llm_client"] = llm_client
        if llm_model:
            kwargs["llm_model"] = llm_model
        if llm_prompt:
            kwargs["llm_prompt"] = llm_prompt

    md = MarkItDown(enable_plugins=False, **kwargs)
    result = md.convert(str(pdf_path))
    text = result.text_content

    pages = text.count("\f") or text.count("<!-- Page") or 0

    return text, pages


def _build_llm_client(llm_service: str | None, api_key: str | None) -> Any:
    """Build an LLM client for MarkItDown image descriptions."""
    svc = llm_service or OPENAI
    if svc == OPENAI:
        try:
            from openai import OpenAI

            return OpenAI(api_key=api_key or os.environ.get(OPENAI_KEY_ENV))
        except ImportError:
            return None
    if svc == ANTHROPIC_SDK:
        try:
            import anthropic

            return anthropic.Anthropic(api_key=api_key or os.environ.get(ANTHROPIC_KEY_ENV))
        except ImportError:
            return None
    return None


def _arg_parser() -> ArgumentParser:
    p = ArgumentParser(
        prog="llm-wiki ingest pdf-markitdown",
        description=(
            "Convert a PDF to markdown using Microsoft MarkItDown (fast, no ML, "
            "best for digital PDFs with embedded text)."
        ),
    )
    add_document_args(p)
    p.add_argument(
        LLM_SERVICE_FLAG,
        default=None,
        choices=[OPENAI, ANTHROPIC_SDK],
        help="LLM service for image descriptions in the PDF (optional)",
    )
    p.add_argument("--llm-model", default=None, help="LLM model name for image descriptions")
    p.add_argument("--api-key", default=None, help="API key for the LLM service")
    p.add_argument(
        "--llm-prompt",
        default=None,
        help="Custom prompt for LLM image descriptions",
    )
    return p


class PdfMarkitdownAdapter(Adapter):
    id: ClassVar[str] = "pdf-markitdown"
    label: ClassVar[str] = "PDF → markdown via MarkItDown (Microsoft, MIT, fast, digital PDFs only)"

    META: ClassVar[AdapterMeta] = AdapterMeta(
        setup_hint="pip install 'markitdown[pdf]'",
        requires=("markitdown[pdf]",),
        notes=(
            "Extracts embedded text only — no OCR. Best for born-digital PDFs. "
            "See: https://github.com/microsoft/markitdown"
        ),
    )

    @classmethod
    def setup_checks(cls, cfg_slice: dict[str, Any]) -> list[str]:
        err = pdf_markitdown_preflight()
        return [err] if err else []

    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        ns = _arg_parser().parse_args(argv)

        err = pdf_markitdown_preflight()
        if err:
            raise SystemExit(err)

        path = require_file(ns.path)
        llm_client = None
        if ns.llm_service:
            llm_client = _build_llm_client(ns.llm_service, ns.api_key)
            if llm_client is None:
                raise SystemExit(
                    f"Could not build LLM client for service '{ns.llm_service}'. "
                    "Check the SDK is installed and the API key is set."
                )

        md, pages = _markitdown_pdf_to_markdown(
            path,
            llm_client=llm_client,
            llm_model=ns.llm_model,
            llm_prompt=ns.llm_prompt,
        )
        dest = save_markdown(vault, path, ns.out, md)

        llm_note = f", LLM={ns.llm_service}/{ns.llm_model}" if ns.llm_service else ""
        return pdf_result(
            vault,
            Conversion(path, dest, format_pages(pages)),
            via=f"MarkItDown{llm_note}",
            details=[
                f"Adapter: pdf-markitdown (Microsoft MarkItDown v{_markitdown_version()})",
                f"LLM image descriptions: {bool(ns.llm_service)}{llm_note}",
            ],
        )


def _markitdown_version() -> str:
    try:
        import markitdown

        return getattr(markitdown, "__version__", "?")
    except ImportError:
        return "?"

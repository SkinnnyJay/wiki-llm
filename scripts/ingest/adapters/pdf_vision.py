"""PDF ingest adapter using Claude Vision (Anthropic API + pdf2image/poppler)."""

from __future__ import annotations

import base64
import io
import os
import shutil
import sys
from argparse import ArgumentParser
from pathlib import Path
from typing import Any, ClassVar

from ingest.adapters._common import (
    ANTHROPIC_SDK,
    MODEL_FLAG,
    TEXT_KEY,
    require_file,
    user_messages,
)
from ingest.adapters._pdf_common import Conversion, add_document_args, pdf_result, save_markdown
from ingest.adapters._venv_engine import format_pages
from ingest.adapters._worker_protocol import ANTHROPIC_KEY_ENV, MAX_PAGES_FLAG
from ingest.base import Adapter, AdapterMeta, IngestResult
from ingest.constants import TEXT_ENCODING
from ingest.pdf_policy import VISION_USD_PER_PAGE, estimate_vision_cost

DEFAULT_MODEL = "claude-sonnet-4-5-20250929"
DEFAULT_DPI = 300

_TRANSCRIPTION_PROMPT = (
    "Transcribe ALL text on this page exactly as it appears. "
    "Use markdown formatting (headings, lists, tables where appropriate). "
    "For any text that is illegible or uncertain, write [illegible] or [?]. "
    "Do NOT infer or fabricate any text — only transcribe what you can actually read. "
    "If this is a title page or table of contents, preserve the layout structure."
)


def _has_pdf2image() -> bool:
    try:
        import pdf2image  # noqa: F401 - availability probe

        return True
    except ImportError:
        return False


def _has_anthropic() -> bool:
    try:
        import anthropic  # noqa: F401 - availability probe

        return True
    except ImportError:
        return False


def pdf_vision_preflight() -> str | None:
    """Return an error message if any dependency is missing, else None."""
    if not _has_pdf2image():
        return (
            "PDF Vision ingest requires pdf2image.\n"
            "  pip install pdf2image anthropic\n"
            "  brew install poppler  # macOS\n"
            "See: skills/references/ingest-pdf.md"
        )
    if not _has_anthropic():
        return (
            "PDF Vision ingest requires the anthropic SDK.\n"
            "  pip install anthropic\n"
            "See: skills/references/ingest-pdf.md"
        )
    if not os.environ.get(ANTHROPIC_KEY_ENV):
        return (
            "ANTHROPIC_API_KEY is not set.\n"
            "  Add it to .claude/settings.local.json → env, or export it in your shell.\n"
            "See: skills/references/ingest-pdf.md"
        )
    if not shutil.which("pdftoppm"):
        return (
            "poppler (pdftoppm) not found on PATH.\n"
            "  macOS: brew install poppler\n"
            "See: skills/references/ingest-pdf.md"
        )
    return None


def _page_to_base64(pdf_path: Path, page_num: int, dpi: int) -> str:
    """Convert a single PDF page (1-indexed) to a base64-encoded PNG."""
    from pdf2image import convert_from_path

    images = convert_from_path(
        str(pdf_path),
        first_page=page_num,
        last_page=page_num,
        dpi=dpi,
        fmt="png",
    )
    buf = io.BytesIO()
    images[0].save(buf, format="PNG")
    return base64.standard_b64encode(buf.getvalue()).decode(TEXT_ENCODING)


def _transcribe_page(client: Any, b64_image: str, page_num: int, model: str) -> str:
    """Send a page image to Claude Vision and return the transcribed text."""
    response = client.messages.create(
        model=model,
        max_tokens=4096,
        messages=user_messages(
            [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": b64_image,
                    },
                },
                {
                    "type": TEXT_KEY,
                    TEXT_KEY: f"Page {page_num}. {_TRANSCRIPTION_PROMPT}",
                },
            ]
        ),
    )
    return response.content[0].text


def _vision_pdf_to_markdown(
    pdf_path: Path,
    *,
    dpi: int = DEFAULT_DPI,
    max_pages: int | None = None,
    model: str = DEFAULT_MODEL,
) -> tuple[str, int]:
    """Convert a PDF to markdown via Claude Vision. Returns (markdown, pages_processed)."""
    import anthropic
    from pdf2image import pdfinfo_from_path

    info = pdfinfo_from_path(str(pdf_path))
    total = info["Pages"]
    n = total if max_pages is None else min(total, max_pages)

    if max_pages is not None and max_pages < total:
        print(
            f"  Vision: processing {n} of {total} pages (--max-pages {max_pages}). "
            "Omit to process all pages.",
            file=sys.stderr,
        )
    else:
        print(f"  Vision: processing {n} page(s) at {dpi} DPI…", file=sys.stderr)

    est_cost = estimate_vision_cost(n)
    print(
        f"  Estimated cost: ~${est_cost:.2f} ({n} pages x ~${VISION_USD_PER_PAGE})",
        file=sys.stderr,
    )

    client = anthropic.Anthropic()
    parts: list[str] = []

    for i in range(1, n + 1):
        if i == 1 or i % 10 == 0 or i == n:
            print(f"  Vision page {i}/{n}…", file=sys.stderr)
        b64 = _page_to_base64(pdf_path, i, dpi)
        text = _transcribe_page(client, b64, i, model)
        parts.append(f"## Page {i}\n\n{text}")

    if not parts:
        raise SystemExit("Vision produced no output.")

    return "\n\n".join(parts), n


def _arg_parser() -> ArgumentParser:
    p = ArgumentParser(prog="llm-wiki ingest pdf")
    add_document_args(p)
    p.add_argument(
        "--dpi",
        type=int,
        default=DEFAULT_DPI,
        help=f"Image resolution per page (default: {DEFAULT_DPI})",
    )
    p.add_argument(
        MAX_PAGES_FLAG,
        type=int,
        default=None,
        metavar="N",
        help="Cap page count (cost control)",
    )
    p.add_argument(
        MODEL_FLAG,
        default=DEFAULT_MODEL,
        help=f"Claude model ID (default: {DEFAULT_MODEL})",
    )
    return p


class PdfVisionAdapter(Adapter):
    id: ClassVar[str] = "pdf"
    label: ClassVar[str] = "PDF → markdown via Claude Vision (Anthropic API)"

    META: ClassVar[AdapterMeta] = AdapterMeta(
        api_key_env=ANTHROPIC_KEY_ENV,
        setup_hint=(
            "pip install pdf2image anthropic; brew install poppler (macOS)  |  "
            "See skills/references/ingest-pdf.md"
        ),
        requires=("pdf2image", ANTHROPIC_SDK, "poppler"),
    )

    @classmethod
    def setup_checks(cls, cfg_slice: dict[str, Any]) -> list[str]:
        err = pdf_vision_preflight()
        return [err] if err else []

    def run(self, vault: Path, cfg: dict[str, Any], argv: list[str]) -> IngestResult:
        ns = _arg_parser().parse_args(argv)

        err = pdf_vision_preflight()
        if err:
            raise SystemExit(err)

        path = require_file(ns.path)
        md, pages = _vision_pdf_to_markdown(
            path,
            dpi=ns.dpi,
            max_pages=ns.max_pages,
            model=ns.model,
        )
        dest = save_markdown(vault, path, ns.out, md)

        return pdf_result(
            vault,
            Conversion(path, dest, format_pages(pages)),
            via="Claude Vision",
            details=["Adapter: pdf-vision", f"Model: {ns.model}", f"DPI: {ns.dpi}"],
        )

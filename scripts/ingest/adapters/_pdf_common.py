"""Arguments and raw/ output shared by the PDF adapters."""

from __future__ import annotations

from argparse import ArgumentParser
from pathlib import Path

from lib.paths import raw_destination

from ingest.adapters._common import PATH_ARG
from ingest.adapters._venv_engine import format_pages
from ingest.adapters._worker_protocol import OUT_FLAG
from ingest.base import IngestResult
from ingest.emit import write_document, wrote_message


def add_document_args(parser: ArgumentParser) -> None:
    parser.add_argument(PATH_ARG, type=Path, help="Path to the PDF file")
    parser.add_argument(OUT_FLAG, type=Path, help="Output path relative to raw/")


def save_markdown(vault: Path, source: Path, out: Path | None, markdown: str) -> Path:
    """Write the converted document under raw/, named after the PDF unless ``out`` is set."""
    dest = raw_destination(vault, out if out else Path(f"{source.stem}.md"))
    write_document(dest, markdown)
    return dest


def pdf_result(
    vault: Path,
    dest: Path,
    *,
    source: Path,
    pages: int | None,
    via: str,
    details: list[str],
) -> IngestResult:
    """Describe a conversion: ``details`` are the engine-specific commit body lines."""
    commit_lines = [*details, f"Pages: {format_pages(pages)}", f"Source: {source}"]
    return IngestResult(
        output_path=dest,
        message=wrote_message(vault, dest, f" ({format_pages(pages)} pages via {via})"),
        commit_body="\n".join(commit_lines),
    )

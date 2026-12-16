"""Which PDF engine handles a file, and why.

The base engine is `pdf.default_adapter`. The choice is made here, outside the
engines, so every engine that runs goes through `run_ingest`'s
`integration_enabled` gate and `setup_checks` warning.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ingest.constants import PDF_MARKER_ADAPTER_ID

VISION_USD_PER_PAGE = 0.02

COST_FALLBACK_ADAPTER = PDF_MARKER_ADAPTER_ID


@dataclass(frozen=True)
class PdfChoice:
    adapter_id: str
    reason: str | None = None


def estimate_vision_cost(pages: int) -> float:
    return pages * VISION_USD_PER_PAGE


def resolve_pdf_adapter(
    cfg: dict[str, Any],
    path: Path | None = None,
    *,
    max_pages: int | None = None,
) -> PdfChoice:
    """Resolve the generic ``pdf`` id to a concrete engine.

    Only counts pages when a cost cap is actually configured — otherwise the
    pure ``pdf-marker`` path would grow a poppler dependency it does not have.
    """
    pdf_cfg = cfg.get("pdf") or {}
    chosen = str(pdf_cfg.get("default_adapter") or "pdf")

    if chosen != "pdf":
        return PdfChoice(chosen)

    max_cost = pdf_cfg.get("max_cost_usd")
    if max_cost is None or path is None:
        return PdfChoice(chosen)

    try:
        from pdf2image import pdfinfo_from_path

        total = int(pdfinfo_from_path(str(path))["Pages"])
    except Exception:
        return PdfChoice(chosen)

    pages = total if max_pages is None else min(total, max_pages)
    est = estimate_vision_cost(pages)
    if est > float(max_cost):
        return PdfChoice(
            COST_FALLBACK_ADAPTER,
            (
                f"estimated ${est:.2f} for {pages} page(s) exceeds "
                f"pdf.max_cost_usd=${float(max_cost):.2f}"
            ),
        )
    return PdfChoice(chosen)

"""Which PDF engine handles a file, and why.

Engine choice used to live *inside* the most expensive engine: `PdfVisionAdapter.run`
estimated the cost and, when it exceeded `pdf.max_cost_usd`, called
`PdfMarkerAdapter().run(...)` directly. That bypassed `run_ingest`'s
`integration_enabled` gate and its `setup_checks` warning, so `llm-wiki ingest pdf`
could silently run an adapter the vault had explicitly disabled.

`pdf.default_adapter` was documented in two places and consumed by no tracked code.
It is the base case here, which makes the documentation true.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: Claude Vision list price used for the pre-flight estimate.
VISION_USD_PER_PAGE = 0.02

#: Free, local engine used when the Vision estimate exceeds the configured cap.
COST_FALLBACK_ADAPTER = "pdf-marker"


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

    # The cap only guards the paid engine.
    if chosen != "pdf":
        return PdfChoice(chosen)

    max_cost = pdf_cfg.get("max_cost_usd")
    if max_cost is None or path is None:
        return PdfChoice(chosen)

    try:
        from pdf2image import pdfinfo_from_path

        total = int(pdfinfo_from_path(str(path))["Pages"])
    except Exception:
        # Cannot count pages (no poppler, unreadable file) — let the engine decide.
        return PdfChoice(chosen)

    pages = total if max_pages is None else min(total, max_pages)
    est = estimate_vision_cost(pages)
    if est > float(max_cost):
        return PdfChoice(
            COST_FALLBACK_ADAPTER,
            f"estimated ${est:.2f} for {pages} page(s) exceeds pdf.max_cost_usd=${float(max_cost):.2f}",
        )
    return PdfChoice(chosen)

"""PDF engine choice belongs to the registry, not to the most expensive engine.

`PdfVisionAdapter.run` used to call `PdfMarkerAdapter().run(...)` directly when the
estimated cost exceeded `pdf.max_cost_usd`. That bypassed `run_ingest`'s
`integration_enabled` gate, so `llm-wiki ingest pdf` on a large file silently ran an
adapter the vault had explicitly disabled. `pdf.default_adapter` was documented in
two places and consumed by no tracked code.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from ingest.pdf_policy import (  # noqa: E402
    COST_FALLBACK_ADAPTER,
    VISION_USD_PER_PAGE,
    PdfChoice,
    estimate_vision_cost,
    resolve_pdf_adapter,
)


def test_default_adapter_is_honoured() -> None:
    """The documented knob had zero tracked consumers before this."""
    choice = resolve_pdf_adapter({"pdf": {"default_adapter": "pdf-markitdown"}})
    assert choice == PdfChoice("pdf-markitdown")


def test_falls_back_to_pdf_when_unset() -> None:
    assert resolve_pdf_adapter({}).adapter_id == "pdf"


def test_no_cap_means_no_page_count(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Counting pages needs poppler; the free path must not require it."""
    def boom(*a, **k):  # pragma: no cover - must not be reached
        raise AssertionError("pdfinfo_from_path called without a cost cap")

    monkeypatch.setitem(
        sys.modules, "pdf2image", type(sys)("pdf2image")
    )
    sys.modules["pdf2image"].pdfinfo_from_path = boom  # type: ignore[attr-defined]
    cfg = {"pdf": {"default_adapter": "pdf", "max_cost_usd": None}}
    assert resolve_pdf_adapter(cfg, tmp_path / "x.pdf").adapter_id == "pdf"


def test_cap_not_exceeded_keeps_vision(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake = type(sys)("pdf2image")
    fake.pdfinfo_from_path = lambda p: {"Pages": 10}  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pdf2image", fake)
    cfg = {"pdf": {"default_adapter": "pdf", "max_cost_usd": 1.0}}
    assert resolve_pdf_adapter(cfg, tmp_path / "x.pdf").adapter_id == "pdf"


def test_cap_exceeded_falls_back_with_a_reason(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake = type(sys)("pdf2image")
    fake.pdfinfo_from_path = lambda p: {"Pages": 400}  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pdf2image", fake)
    cfg = {"pdf": {"default_adapter": "pdf", "max_cost_usd": 1.0}}
    choice = resolve_pdf_adapter(cfg, tmp_path / "big.pdf")
    assert choice.adapter_id == COST_FALLBACK_ADAPTER
    assert choice.reason and "max_cost_usd" in choice.reason


def test_max_pages_limits_the_estimate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake = type(sys)("pdf2image")
    fake.pdfinfo_from_path = lambda p: {"Pages": 400}  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pdf2image", fake)
    cfg = {"pdf": {"default_adapter": "pdf", "max_cost_usd": 1.0}}
    assert resolve_pdf_adapter(cfg, tmp_path / "big.pdf", max_pages=10).adapter_id == "pdf"


def test_unreadable_pdf_does_not_crash_resolution(tmp_path: Path) -> None:
    cfg = {"pdf": {"default_adapter": "pdf", "max_cost_usd": 1.0}}
    assert resolve_pdf_adapter(cfg, tmp_path / "missing.pdf").adapter_id == "pdf"


def test_cost_estimate_uses_the_shared_constant() -> None:
    assert estimate_vision_cost(50) == pytest.approx(50 * VISION_USD_PER_PAGE)


def test_cost_fallback_respects_a_disabled_adapter(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The whole point: the fallback now goes through run_ingest's gate."""
    from ingest.registry import run_ingest

    fake = type(sys)("pdf2image")
    fake.pdfinfo_from_path = lambda p: {"Pages": 400}  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pdf2image", fake)

    pdf = tmp_path / "big.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    cfg = {
        "pdf": {"default_adapter": "pdf", "max_cost_usd": 1.0},
        "integrations": {"pdf-marker": {"enabled": False}},
    }
    with pytest.raises(SystemExit) as exc:
        run_ingest(tmp_path, cfg, "pdf", [str(pdf)])
    assert "pdf-marker" in str(exc.value)
    assert "disabled" in str(exc.value)

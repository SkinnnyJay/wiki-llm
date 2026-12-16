"""PDF engine choice belongs to the registry, not to the most expensive engine, so
a cost fallback cannot run an adapter the vault has disabled.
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
    """`pdf.default_adapter` picks the engine."""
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
    """The fallback goes through run_ingest's gate."""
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


def test_cost_fallback_keeps_shared_flags_and_drops_vision_only_ones(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from ingest import registry

    fake = type(sys)("pdf2image")
    fake.pdfinfo_from_path = lambda p: {"Pages": 400}  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pdf2image", fake)

    seen: list[list[str]] = []

    class Marker:
        @classmethod
        def setup_checks(cls, cfg_slice):
            return []

        def run(self, vault, cfg, argv):
            seen.append(argv)

    monkeypatch.setattr(registry, "get_adapter", lambda adapter_id: Marker())
    cfg = {"pdf": {"default_adapter": "pdf", "max_cost_usd": 1.0}}
    pdf = str(tmp_path / "big.pdf")
    argv = ["--dpi", "200", pdf, "--model", "m", "--max-pages", "100", "--out", "a.md"]
    registry.run_ingest(tmp_path, cfg, "pdf", argv, force_adapter=True)

    assert seen == [[pdf, "--out", "a.md", "--max-pages", "100"]]
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "100 page(s)" in captured.err

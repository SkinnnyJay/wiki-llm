"""One "run an engine in an isolated venv" model, and an honest page count.

pdf_marker and pdf_mineru each carried byte-identical copies of: locate the repo
root, find `.venv-<engine>/bin/python`, probe with `find_spec`, shell out to a
worker that prints `__PAGES__:<n>` on stderr. The wire protocol was restated at
four sites and defined nowhere.

`pages: int` also conflated "zero pages" with "could not determine", and three of
the four PDF adapters rendered that as "0 pages via <engine>" -- a false count
that reached the git commit body.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from ingest.adapters._venv_engine import (  # noqa: E402
    VenvEngine,
    engine_env,
    engine_preflight,
    engine_python,
    format_pages,
    parse_pages,
    repo_root,
)

FAKE = VenvEngine(
    venv_dir=".venv-nope",
    probe_module="definitely_not_installed",
    worker_script="_nope.py",
    display_name="Nope",
    install_hint="  pip install nope",
)


@pytest.mark.parametrize(
    "stderr,expected",
    [
        ("__PAGES__:12", 12),
        ("__PAGES__:0", 0),
        ("__PAGES__:unknown", None),
        ("noise\n__PAGES__:7\nmore", 7),
        ("no marker", None),
        ("", None),
    ],
)
def test_parse_pages(stderr: str, expected: int | None) -> None:
    assert parse_pages(stderr) == expected


@pytest.mark.parametrize("pages,rendered", [(0, "0"), (5, "5"), (None, "unknown")])
def test_format_pages_distinguishes_zero_from_unknown(pages, rendered) -> None:
    assert format_pages(pages) == rendered


def test_repo_root_is_found() -> None:
    assert repo_root() == REPO


def test_missing_venv_reports_the_install_hint() -> None:
    assert engine_python(FAKE) is None
    msg = engine_preflight(FAKE)
    assert msg and ".venv-nope" in msg and "pip install nope" in msg


def test_env_sets_the_mps_fallback_and_inherits_the_caller() -> None:
    env = engine_env(FAKE, {"EXTRA": "1"})
    assert env["PYTORCH_ENABLE_MPS_FALLBACK"] == "1"
    assert env["EXTRA"] == "1"
    assert "PATH" in env, "caller env must pass through for API keys"


@pytest.mark.parametrize("name", ["pdf_marker.py", "pdf_mineru.py"])
def test_engines_no_longer_carry_their_own_copy(name: str) -> None:
    src = (REPO / "scripts" / "ingest" / "adapters" / name).read_text(encoding="utf-8")
    assert "def _repo_root(" not in src, f"{name} redefines repo discovery"
    assert "_venv_engine import" in src


@pytest.mark.parametrize(
    "name", ["pdf_marker.py", "pdf_mineru.py", "pdf_vision.py", "pdf_markitdown.py"]
)
def test_all_pdf_adapters_render_pages_the_same_way(name: str) -> None:
    """Three of four printed a bare `{pages}`, so an unknown count read as 0."""
    src = (REPO / "scripts" / "ingest" / "adapters" / name).read_text(encoding="utf-8")
    assert "format_pages(pages)" in src, f"{name} renders pages without format_pages"


@pytest.mark.parametrize("name", ["_marker_subprocess.py", "_mineru_subprocess.py"])
def test_workers_can_report_unknown(name: str) -> None:
    src = (REPO / "scripts" / "ingest" / "adapters" / name).read_text(encoding="utf-8")
    assert "unknown" in src, f"{name} cannot express an undetermined page count"


def _fake_engine(tmp_path, worker_body: str):
    """A VenvEngine whose 'venv' python is the current interpreter."""
    import sys

    from ingest.adapters import _venv_engine as ve

    (tmp_path / "scripts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "scripts" / "llm_wiki.py").write_text("", encoding="utf-8")
    bindir = tmp_path / ".venv-fake" / "bin"
    bindir.mkdir(parents=True)
    (bindir / "python3").symlink_to(sys.executable)
    worker = Path(ve.__file__).resolve().parent / "_fake_worker.py"
    worker.write_text(worker_body, encoding="utf-8")
    return ve.VenvEngine(
        venv_dir=".venv-fake",
        probe_module="json",
        worker_script="_fake_worker.py",
        display_name="Fake",
        install_hint="n/a",
    ), worker


def test_run_engine_rejects_empty_output(tmp_path, monkeypatch):
    """A worker exiting 0 having written nothing must not yield an empty document.

    run_engine existed for two commits without a single caller, so this guard was
    claimed but not in force; both PDF adapters now route through it.
    """
    from ingest.adapters import _venv_engine as ve

    engine, worker = _fake_engine(tmp_path, "import sys; sys.exit(0)\n")
    monkeypatch.setattr(ve, "repo_root", lambda: tmp_path)
    try:
        with pytest.raises(SystemExit, match="produced no output"):
            ve.run_engine(engine, tmp_path / "x.pdf")
    finally:
        worker.unlink(missing_ok=True)


def test_run_engine_returns_text_and_pages(tmp_path, monkeypatch, capsys):
    """Happy path: markdown from the temp file, pages off the __PAGES__ line."""
    from ingest.adapters import _venv_engine as ve

    body = (
        "import sys\n"
        "out = sys.argv[sys.argv.index('--out') + 1]\n"
        "open(out, 'w').write('# hi\\n')\n"
        "print('__PAGES__:7', file=sys.stderr)\n"
    )
    engine, worker = _fake_engine(tmp_path, body)
    monkeypatch.setattr(ve, "repo_root", lambda: tmp_path)
    try:
        text, pages = ve.run_engine(engine, tmp_path / "x.pdf")
    finally:
        worker.unlink(missing_ok=True)
    assert text == "# hi\n"
    assert pages == 7
    # Worker chatter must not contaminate stdout.
    assert "__PAGES__" in capsys.readouterr().err

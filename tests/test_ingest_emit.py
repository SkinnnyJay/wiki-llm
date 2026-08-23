"""One emission tail; "nothing usable came back" is a value, not five policies.

Each adapter invented its own answer: web_playwright substituted a placeholder,
url wrote a header-only document silently, web_firecrawl raised on an empty CLI
response yet wrote the *error payload* as the document body on the REST path,
brave_search emitted a bare header for zero results, twitter passed unparsed CLI
output through verbatim. All reported plain success, and the artifact flowed into
post_ingest to be hashed, dedup-registered, tagged and committed as a real source.

`web_firecrawl` also used a fixed `firecrawl/page.md`, so every `--out`-less
ingest overwrote the previous one.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from ingest.emit import EmptyIngestError, RawEmission, emit_raw  # noqa: E402
from ingest.registry import adapter_map  # noqa: E402


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    v = tmp_path / "llm-wiki"
    (v / "raw").mkdir(parents=True)
    return v


def test_writes_and_reports_the_path(vault: Path) -> None:
    r = emit_raw(vault, "x/a.md", RawEmission(body="# a\n", source="u", backend="b"))
    assert r.output_path == (vault / "raw" / "x" / "a.md").resolve()
    assert r.output_path.read_text(encoding="utf-8") == "# a\n"
    assert "Wrote" in r.message


def test_backend_and_source_reach_the_commit_body(vault: Path) -> None:
    """Which backend served the request was computed and then discarded."""
    r = emit_raw(vault, "a.md", RawEmission(body="x", source="https://e.test", backend="firecrawl-cli"))
    assert "backend: firecrawl-cli" in (r.commit_body or "")
    assert "source: https://e.test" in (r.commit_body or "")


def test_empty_body_without_a_reason_is_refused(vault: Path) -> None:
    with pytest.raises(EmptyIngestError):
        emit_raw(vault, "a.md", RawEmission(body="   \n", source="u", backend="b"))
    assert not (vault / "raw" / "a.md").exists()


def test_empty_body_with_a_reason_is_written_and_marked(vault: Path) -> None:
    r = emit_raw(
        vault, "a.md",
        RawEmission(body="", source="u", backend="b", degraded="page was blocked"),
    )
    assert r.output_path.is_file()
    assert "degraded" in r.message and "blocked" in r.message
    assert "degraded: page was blocked" in (r.commit_body or "")


def test_degradation_is_absent_from_a_clean_result(vault: Path) -> None:
    r = emit_raw(vault, "a.md", RawEmission(body="ok", source="u", backend="b"))
    assert "degraded" not in r.message
    assert "degraded" not in (r.commit_body or "")


def test_path_escape_is_still_refused(vault: Path) -> None:
    with pytest.raises(SystemExit):
        emit_raw(vault, "../../escape.md", RawEmission(body="x", source="u", backend="b"))


class TestFirecrawlPath:
    def test_default_path_is_derived_from_the_host(self) -> None:
        """A fixed filename overwrote every prior --out-less ingest."""
        import inspect

        src = inspect.getsource(adapter_map()["firecrawl"])
        assert 'Path("firecrawl/page.md")' not in src
        assert "urlparse" in src and "netloc" in src

    def test_rest_path_marks_a_missing_markdown_field(self, monkeypatch) -> None:
        """It used to write the API's error object as the document body."""
        import json as _json

        from ingest.adapters import web_firecrawl as fc

        payload = _json.dumps({"success": False, "error": "bad key"}).encode()
        monkeypatch.setattr(
            fc, "safe_request", lambda *a, **k: (payload, "https://api.test", "application/json")
        )
        monkeypatch.setenv("FIRECRAWL_API_KEY", "k")
        body, degraded = fc.FirecrawlAdapter()._fetch_via_api(
            "https://e.test", {"api_key_env": "FIRECRAWL_API_KEY"}
        )
        assert degraded and "markdown" in degraded
        assert "bad key" in body, "the payload is still kept, just not called success"

    def test_rest_path_returns_markdown_cleanly(self, monkeypatch) -> None:
        import json as _json

        from ingest.adapters import web_firecrawl as fc

        payload = _json.dumps({"data": {"markdown": "# real content"}}).encode()
        monkeypatch.setattr(
            fc, "safe_request", lambda *a, **k: (payload, "https://api.test", "application/json")
        )
        monkeypatch.setenv("FIRECRAWL_API_KEY", "k")
        body, degraded = fc.FirecrawlAdapter()._fetch_via_api(
            "https://e.test", {"api_key_env": "FIRECRAWL_API_KEY"}
        )
        assert degraded is None
        assert body == "# real content"


@pytest.mark.parametrize(
    "adapter_id",
    ["url", "playwright", "brave", "perplexity", "hackernews", "youtube", "firecrawl"],
)
def test_adapter_uses_the_shared_emission_tail(adapter_id: str) -> None:
    import inspect

    src = inspect.getsource(adapter_map()[adapter_id])
    assert "emit_raw(" in src, f"{adapter_id} still writes its own tail"

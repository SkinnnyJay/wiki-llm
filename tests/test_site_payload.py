"""The wiki-data.json contract: every field has a reader, every reader a writer.

Three fields were phantom. `og` was written on every node and read by nothing
(the `base_url` plumbing existed only to fill `og.url`); `meta.ogBaseUrl` was
written and never read; `meta.folderLabels` was *read* by templates/site/app.js
and never written, so the lookup was permanently `{}` and only the regex
heuristic ever ran.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from lib.config_loader import DEFAULTS, deep_merge  # noqa: E402
from lib.sitegen import collect_wiki, wiki_data_meta  # noqa: E402

APP_JS = REPO / "templates" / "site" / "app.js"


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    v = tmp_path / "llm-wiki"
    (v / "wiki" / "topics").mkdir(parents=True)
    (v / "wiki" / "index.md").write_text("# Index\n\n[[topics/a]]\n", encoding="utf-8")
    (v / "wiki" / "topics" / "a.md").write_text(
        "---\ntitle: A\n---\n# A\n\nbody\n", encoding="utf-8"
    )
    return v


def test_node_keys_are_exactly_what_the_viewer_consumes(vault: Path) -> None:
    graph = collect_wiki(vault, DEFAULTS)
    assert graph["nodes"], "fixture produced no nodes"
    for node in graph["nodes"]:
        assert set(node) == {"id", "path", "title", "markdown"}, node


def test_og_block_is_gone(vault: Path) -> None:
    payload = json.dumps(collect_wiki(vault, DEFAULTS))
    assert '"og"' not in payload


def test_meta_keys_are_exactly_what_the_viewer_consumes(vault: Path) -> None:
    meta = wiki_data_meta(vault, DEFAULTS)
    assert set(meta) == {
        "vaultAbsolutePath",
        "openFileScheme",
        "folderLabels",
        "personaName",
    }
    assert "ogBaseUrl" not in meta


def test_folder_labels_reach_the_viewer(vault: Path) -> None:
    """app.js reads meta.folderLabels; nothing ever wrote it."""
    cfg = deep_merge(DEFAULTS, {"viewer": {"folder_labels": {"topics": "Deep Dives"}}})
    assert wiki_data_meta(vault, cfg)["folderLabels"] == {"topics": "Deep Dives"}


def test_folder_labels_default_to_empty_not_missing(vault: Path) -> None:
    assert wiki_data_meta(vault, DEFAULTS)["folderLabels"] == {}


def test_folder_labels_tolerates_a_bad_config_value(vault: Path) -> None:
    cfg = deep_merge(DEFAULTS, {"viewer": {"folder_labels": "not-a-dict"}})
    assert wiki_data_meta(vault, cfg)["folderLabels"] == {}


def test_every_meta_key_the_viewer_reads_is_emitted(vault: Path) -> None:
    """Catches the reverse drift: app.js reading a key nothing writes."""
    js = APP_JS.read_text(encoding="utf-8")
    # `meta` is shadowed by a DOM element inside the ledger renderer, so ignore
    # method calls (`meta.appendChild(...)`) and keep only property reads.
    read_keys = set(re.findall(r"\bmeta\.([A-Za-z_]\w*)(?![\w(])", js))
    emitted = set(wiki_data_meta(vault, DEFAULTS))
    missing = sorted(read_keys - emitted)
    assert not missing, f"app.js reads meta keys nothing emits: {missing}"


class TestMockFixture:
    """`templates/site/_mock/` was a stale fork of the viewer, not a mock."""

    MOCK = REPO / "templates" / "site" / "_mock"

    def test_mock_holds_no_second_copy_of_the_app(self) -> None:
        copies = sorted(p.name for p in self.MOCK.glob("*") if p.suffix in {".js", ".css"})
        assert not copies, f"mock must not fork viewer code: {copies}"

    def test_mock_page_loads_the_real_assets(self) -> None:
        html = (self.MOCK / "index.html").read_text(encoding="utf-8")
        assert "../app.js" in html and "../styles.css" in html

    def test_mock_page_inherits_the_hardened_script_pins(self) -> None:
        """The fork had shipped without subresource integrity."""
        html = (self.MOCK / "index.html").read_text(encoding="utf-8")
        real = (REPO / "templates" / "site" / "index.html").read_text(encoding="utf-8")
        assert html.count("integrity=") == real.count("integrity=")

    def test_mock_keeps_the_data_fixture(self) -> None:
        data = json.loads((self.MOCK / "wiki-data.json").read_text(encoding="utf-8"))
        assert "nodes" in data

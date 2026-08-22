# tests/test_tagger.py
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import pytest
from ingest.tagger import detect_tags, merge_tags, rebuild_tag_index, register_tags


def test_detect_tags_from_path():
    result = detect_tags("# Some content", Path("raw/auth/decision.md"), {})
    assert "auth" in result.tags


def test_detect_tags_from_h1():
    result = detect_tags("# Auth Migration Decision\n\nContent.", Path("raw/note.md"), {})
    assert "auth" in result.tags
    assert "migration" in result.tags

def test_detect_tags_from_obsidian_frontmatter():
    body = "---\ntitle: Note\ntags: [auth, billing]\n---\n\n# Content"
    result = detect_tags(body, Path("raw/note.md"), {})
    assert "auth" in result.tags
    assert "billing" in result.tags

def test_detect_tags_source_is_auto():
    result = detect_tags("# Auth\nContent", Path("raw/note.md"), {})
    assert result.source == "auto"

def test_merge_manual_overrides():
    result = merge_tags(auto=["auth"], manual=["billing"], llm=[])
    assert "billing" in result.tags
    assert "auto+manual" == result.source

def test_merge_source_sorted():
    result = merge_tags(auto=["auth"], manual=["x"], llm=["y"])
    assert result.source == "auto+llm+manual"

def test_merge_deduplicates():
    result = merge_tags(auto=["auth", "auth"], manual=["auth"], llm=[])
    assert result.tags.count("auth") == 1

def test_register_and_lookup_tags(tmp_path):
    register_tags(tmp_path, ["auth", "billing"], tmp_path / "raw" / "a.md")
    index_path = tmp_path / "raw" / ".tags.json"
    assert index_path.exists()
    data = json.loads(index_path.read_text())
    assert str(tmp_path / "raw" / "a.md") in data["auth"]
    assert str(tmp_path / "raw" / "a.md") in data["billing"]

def test_register_tags_atomic(tmp_path):
    register_tags(tmp_path, ["auth"], tmp_path / "raw" / "a.md")
    register_tags(tmp_path, ["auth"], tmp_path / "raw" / "b.md")
    data = json.loads((tmp_path / "raw" / ".tags.json").read_text())
    assert len(data["auth"]) == 2

def test_corrupt_tags_json_fail_closed(tmp_path):
    from lib.json_index import CorruptIndexError

    (tmp_path / "raw").mkdir()
    (tmp_path / "raw" / ".tags.json").write_text("NOT JSON")
    with pytest.raises(CorruptIndexError):
        register_tags(tmp_path, ["auth"], tmp_path / "raw" / "a.md")
    assert list((tmp_path / "raw").glob(".tags.json.corrupt.*"))

def test_rebuild_tag_index(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "a.md").write_text("---\nllm_wiki_tags: [auth, billing]\n---\n# A")
    (raw / "b.md").write_text("---\nllm_wiki_tags: [auth]\n---\n# B")
    count = rebuild_tag_index(tmp_path)
    assert count == 2
    data = json.loads((raw / ".tags.json").read_text())
    assert len(data["auth"]) == 2
    assert len(data["billing"]) == 1


def test_llm_detect_knob_is_not_silently_inert(tmp_path, capsys):
    """`ingestion_tagging.llm_detect` shipped in DEFAULTS and both vault configs
    but nothing ever called detect_tags_llm, so enabling it did nothing at all —
    no tags, no warning, no error."""
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).parent.parent / "scripts"))
    from lib.ingest_finish import post_ingest

    vault = tmp_path / "v"
    (vault / "raw").mkdir(parents=True)
    (vault / "wiki").mkdir()
    cfg = {
        "ingestion_security": {"enabled": False},
        "ingestion_dedup": {"enabled": False},
        "ingestion_tagging": {"enabled": True, "auto_detect": True, "llm_detect": True},
    }
    md = vault / "raw" / "doc.md"
    md.write_text("# Doc\n\nbody\n", encoding="utf-8")
    assert post_ingest(vault, cfg, md) == 0
    err = capsys.readouterr().err
    assert "llm_detect" in err and "not implemented" in err


def test_llm_detect_off_produces_no_warning(tmp_path, capsys):
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).parent.parent / "scripts"))
    from lib.ingest_finish import post_ingest

    vault = tmp_path / "v"
    (vault / "raw").mkdir(parents=True)
    (vault / "wiki").mkdir()
    cfg = {
        "ingestion_security": {"enabled": False},
        "ingestion_dedup": {"enabled": False},
        "ingestion_tagging": {"enabled": True, "auto_detect": True, "llm_detect": False},
    }
    md = vault / "raw" / "doc.md"
    md.write_text("# Doc\n\nbody\n", encoding="utf-8")
    assert post_ingest(vault, cfg, md) == 0
    assert "llm_detect" not in capsys.readouterr().err


def test_detect_tags_llm_raises_rather_than_returning_empty():
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).parent.parent / "scripts"))
    import pytest as _pytest
    from ingest.tagger import LlmTaggingUnavailable, detect_tags_llm

    with _pytest.raises(LlmTaggingUnavailable):
        detect_tags_llm("body", {})

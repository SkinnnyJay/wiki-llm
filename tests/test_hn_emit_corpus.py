import json
from pathlib import Path

import pytest

from benchmarks.hn.emit_corpus import emit_corpus

STORY = {
    "objectID": "111", "title": "A story", "url": "https://example.com/a",
    "points": 99, "author": "alice", "created_at": "2026-08-22T19:04:41Z",
}


def _make_cache(tmp_path: Path, *, with_article: bool = True) -> Path:
    cache = tmp_path / "cache"
    d = cache / "111"
    d.mkdir(parents=True)
    (d / "story.json").write_text(json.dumps(STORY))
    (d / "comments.json").write_text(json.dumps(
        {"children": [{"id": 1, "author": "bob", "text": "Claim.",
                       "children": [{"id": 2, "author": "carol", "text": "Rebuttal.", "children": []}]}]}
    ))
    (d / "meta.json").write_text(json.dumps({"article_status": "ok" if with_article else "http_403"}))
    if with_article:
        (d / "article.html").write_text("<p>" + ("Article body. " * 40) + "</p>")
        (d / "article_meta.json").write_text(json.dumps({"final_url": "https://example.com/a"}))
    return cache


def test_emits_two_documents_per_story(tmp_path):
    counts = emit_corpus(_make_cache(tmp_path), tmp_path / "raw")
    assert counts == {"stories": 1, "article_docs": 1, "discussion_docs": 1, "skipped": 0}
    day = tmp_path / "raw" / "hn" / "2026-08-22"
    assert (day / "111-article.md").is_file()
    assert (day / "111-discussion.md").is_file()


def test_failed_article_still_emits_both_documents(tmp_path):
    counts = emit_corpus(_make_cache(tmp_path, with_article=False), tmp_path / "raw")
    assert counts["article_docs"] == 1
    assert counts["discussion_docs"] == 1
    doc = (tmp_path / "raw" / "hn" / "2026-08-22" / "111-article.md").read_text()
    assert "hn_fetch_status: http_403" in doc


def test_skips_directory_missing_story_json(tmp_path):
    cache = _make_cache(tmp_path)
    (cache / "222").mkdir()
    counts = emit_corpus(cache, tmp_path / "raw")
    assert counts["skipped"] == 1
    assert counts["stories"] == 1


def test_limit_caps_stories(tmp_path):
    cache = _make_cache(tmp_path)
    for sid in ("222", "333"):
        d = cache / sid
        d.mkdir()
        (d / "story.json").write_text(json.dumps(dict(STORY, objectID=sid)))
        (d / "comments.json").write_text(json.dumps({"children": []}))
        (d / "meta.json").write_text(json.dumps({"article_status": "no_url"}))
    assert emit_corpus(cache, tmp_path / "raw", limit=2)["stories"] == 2


def test_emitted_documents_pass_raw_validation(tmp_path):
    from lib.raw_markdown import validate_raw_markdown

    emit_corpus(_make_cache(tmp_path), tmp_path / "raw")
    for p in (tmp_path / "raw").rglob("*.md"):
        assert validate_raw_markdown(p.read_text()) == [], p


def test_skips_story_json_that_is_not_an_object(tmp_path):
    cache = _make_cache(tmp_path)
    d = cache / "222"
    d.mkdir()
    (d / "story.json").write_text(json.dumps([1, 2, 3]))
    counts = emit_corpus(cache, tmp_path / "raw")
    assert counts["skipped"] == 1
    assert counts["stories"] == 1


def test_non_dict_meta_json_does_not_abort_run(tmp_path):
    cache = _make_cache(tmp_path)
    (cache / "111" / "meta.json").write_text(json.dumps(["not", "a", "dict"]))
    counts = emit_corpus(cache, tmp_path / "raw")
    assert counts == {"stories": 1, "article_docs": 1, "discussion_docs": 1, "skipped": 0}


def test_hostile_article_status_is_replaced_with_unknown(tmp_path):
    cache = _make_cache(tmp_path)
    (cache / "111" / "meta.json").write_text(
        json.dumps({"article_status": "ok\n---\nhn_evil: true"})
    )
    emit_corpus(cache, tmp_path / "raw")
    doc = (tmp_path / "raw" / "hn" / "2026-08-22" / "111-article.md").read_text()
    assert "hn_fetch_status: unknown" in doc
    assert "hn_evil" not in doc


def test_path_traversal_story_id_is_skipped(tmp_path):
    cache = _make_cache(tmp_path)
    d = cache / "222"
    d.mkdir()
    (d / "story.json").write_text(json.dumps(dict(STORY, objectID="../../evil")))
    (d / "comments.json").write_text(json.dumps({"children": []}))
    (d / "meta.json").write_text(json.dumps({"article_status": "no_url"}))
    counts = emit_corpus(cache, tmp_path / "raw")
    assert counts["skipped"] == 1
    assert counts["stories"] == 1
    assert not list(tmp_path.rglob("*evil*"))


def test_article_status_with_trailing_newline_is_replaced_with_unknown(tmp_path):
    cache = _make_cache(tmp_path)
    (cache / "111" / "meta.json").write_text(json.dumps({"article_status": "ok\n"}))
    emit_corpus(cache, tmp_path / "raw")
    doc = (tmp_path / "raw" / "hn" / "2026-08-22" / "111-article.md").read_text()
    assert "hn_fetch_status: unknown" in doc
    assert "hn_fetch_status: ok" not in doc


def test_missing_cache_dir_gives_clear_message(tmp_path):
    with pytest.raises(SystemExit, match="Cache directory not found"):
        emit_corpus(tmp_path / "does-not-exist", tmp_path / "raw")


def test_unexpected_story_shape_is_skipped_not_fatal(tmp_path):
    """One story's malformed data (e.g. a non-numeric points field) must not
    abort a run over the rest of the cache."""
    cache = _make_cache(tmp_path)
    (cache / "111" / "story.json").write_text(json.dumps(dict(STORY, points="not-a-number")))
    d = cache / "222"
    d.mkdir()
    (d / "story.json").write_text(json.dumps(dict(STORY, objectID="222")))
    (d / "comments.json").write_text(json.dumps({"children": []}))
    (d / "meta.json").write_text(json.dumps({"article_status": "no_url"}))
    counts = emit_corpus(cache, tmp_path / "raw")
    assert counts["skipped"] == 1
    assert counts["stories"] == 1
    assert (tmp_path / "raw" / "hn" / "2026-08-22" / "222-article.md").is_file()


def test_missing_created_at_lands_in_undated(tmp_path):
    cache = _make_cache(tmp_path)
    (cache / "111" / "story.json").write_text(json.dumps(dict(STORY, created_at="")))
    emit_corpus(cache, tmp_path / "raw")
    assert (tmp_path / "raw" / "hn" / "undated" / "111-article.md").is_file()
    assert (tmp_path / "raw" / "hn" / "undated" / "111-discussion.md").is_file()

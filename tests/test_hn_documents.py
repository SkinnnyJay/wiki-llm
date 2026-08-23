from __future__ import annotations

from lib.raw_markdown import validate_raw_markdown  # conftest puts scripts/ on sys.path

from benchmarks.hn.documents import (
    build_article_document,
    build_discussion_document,
    sanitize_raw_body,
)

STORY = {
    "objectID": "49402741",
    "title": "hdiutil is deprecated in macOS 27",
    "url": "https://example.com/post",
    "points": 170,
    "author": "alice",
    "created_at": "2026-08-22T19:04:41Z",
}


def test_sanitize_removes_nul_bytes():
    assert "\x00" not in sanitize_raw_body("a\x00b")


FENCE = "`" * 3  # see documents.py: literal fences cannot live inside markdown


def test_sanitize_balances_odd_code_fences():
    out = sanitize_raw_body(f"intro\n{FENCE}\ncode goes here")
    assert validate_raw_markdown(out) == []


def test_sanitize_leaves_balanced_fences_alone():
    body = f"intro\n{FENCE}\ncode\n{FENCE}\nafter"
    assert sanitize_raw_body(body).count(FENCE) == 2


def test_sanitize_wraps_overlong_lines():
    out = sanitize_raw_body("x" * 250_000)
    assert validate_raw_markdown(out) == []


def test_sanitize_normalizes_crlf():
    assert "\r" not in sanitize_raw_body("a\r\nb\rc")


def test_article_document_has_frontmatter_and_provenance():
    doc = build_article_document(STORY, "<p>Body text here.</p>", {"final_url": "https://example.com/post"}, "ok")
    assert doc.startswith("---\n")
    assert "hn_story_id: 49402741" in doc
    assert "hn_doc_type: article" in doc
    assert "https://example.com/post" in doc
    assert "Body text here." in doc
    assert validate_raw_markdown(doc) == []


def test_article_document_records_failed_fetch():
    doc = build_article_document(STORY, None, {}, "http_403")
    assert "hn_fetch_status: http_403" in doc
    assert "not retrieved" in doc.lower()
    assert validate_raw_markdown(doc) == []


def test_discussion_document_indents_by_depth():
    item = {"children": [
        {"id": 1, "author": "bob", "text": "Root claim.", "children": [
            {"id": 2, "author": "carol", "text": "I disagree.", "children": []}
        ]}
    ]}
    doc = build_discussion_document(STORY, item)
    assert "hn_doc_type: discussion" in doc
    assert "bob" in doc and "carol" in doc
    assert doc.index("Root claim.") < doc.index("I disagree.")
    assert validate_raw_markdown(doc) == []


def test_discussion_document_survives_empty_thread():
    doc = build_discussion_document(STORY, {"children": []})
    assert "hn_doc_type: discussion" in doc
    assert validate_raw_markdown(doc) == []


def test_comment_html_tags_are_stripped():
    item = {"children": [
        {"id": 1, "author": "b",
         "text": 'First para<p>Second para with <a href="https://x.test">a link</a>',
         "children": [{"id": 2, "author": "c", "text": "reply", "children": []}]}
    ]}
    doc = build_discussion_document(STORY, item)
    assert "<p>" not in doc
    assert "<a href" not in doc
    assert "First para" in doc and "Second para" in doc and "a link" in doc


def test_escaped_markup_in_a_comment_stays_inert():
    item = {"children": [
        {"id": 1, "author": "b", "text": "beware &lt;script&gt;evil()&lt;/script&gt;",
         "children": [{"id": 2, "author": "c", "text": "reply", "children": []}]}
    ]}
    doc = build_discussion_document(STORY, item)
    assert "<script>evil()</script>" in doc  # unescaped once, never re-stripped


def test_comment_html_entities_are_unescaped():
    item = {"children": [
        {"id": 1, "author": "b", "text": "Tom &amp; Jerry &#x27;quoted&#x27;", "children": [
            {"id": 2, "author": "c", "text": "reply", "children": []}]}
    ]}
    doc = build_discussion_document(STORY, item)
    assert "Tom & Jerry 'quoted'" in doc
    assert "&amp;" not in doc


def test_title_with_yaml_special_characters_is_quoted_safely():
    story = dict(STORY, title='He said: "no" — really')
    doc = build_article_document(story, "<p>x</p>", {}, "ok")
    fm = doc.split("---")[1]
    line = [ln for ln in fm.splitlines() if ln.startswith("hn_title:")][0]
    assert line == 'hn_title: "He said: \\"no\\" — really"'


def test_interleaved_tag_and_entity_reassembles_as_literal_text():
    """Document real behavior: an inline tag interleaved with an escaped
    sequence can reassemble on unescape into tag-looking text. This is
    acceptable because these files are plain-text evidence, never rendered
    as HTML, and fixing it would destroy legitimate markup discussion."""
    item = {"children": [
        {"id": 1, "author": "b", "text": '&lt;<a href="http://e.com">l</a>b&gt;',
         "children": [{"id": 2, "author": "c", "text": "reply", "children": []}]}
    ]}
    doc = build_discussion_document(STORY, item)
    assert "<lb>" in doc


def test_article_document_ok_but_empty_extraction():
    """When fetch succeeds (ok status) but extraction finds nothing
    (video page, SPA shell, etc.), the fallback message must not claim
    retrieval failed."""
    doc = build_article_document(STORY, "<p></p>", {}, "ok")
    assert "no readable text could be extracted" in doc
    assert "fetch status: ok" in doc
    assert "was not retrieved" not in doc

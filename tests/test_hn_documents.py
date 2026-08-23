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


def test_discussion_document_reports_total_and_dropped():
    """hn_comments_total counts every node actually present in the fetched
    tree (via count_comment_nodes), NOT Algolia's story.num_comments -- so
    dropped reflects exactly what select_comments's structural filter
    removed, not an unrelated fetch-vs-API gap. Two short childless roots
    here are present in the tree but filtered out entirely."""
    item = {"children": [
        {"id": 1, "author": "bob", "text": "Root claim.", "children": [
            {"id": 2, "author": "carol", "text": "I disagree.", "children": []}
        ]},
        {"id": 3, "author": "dave", "text": "short", "children": []},
        {"id": 4, "author": "eve", "text": "also short", "children": []},
    ]}
    doc = build_discussion_document(STORY, item)
    assert "hn_comments_kept: 2" in doc
    assert "hn_comments_total: 4" in doc
    assert "hn_comments_dropped: 2" in doc
    assert "Truncated: 2 of 4" in doc
    assert validate_raw_markdown(doc) == []


def test_discussion_document_omits_banner_when_nothing_dropped():
    item = {"children": [
        {"id": 1, "author": "bob", "text": "Root claim.", "children": [
            {"id": 2, "author": "carol", "text": "I disagree.", "children": []}
        ]}
    ]}
    doc = build_discussion_document(STORY, item)
    assert "hn_comments_total: 2" in doc
    assert "hn_comments_dropped: 0" in doc
    assert "Truncated:" not in doc


def test_discussion_document_with_huge_comment_passes_validation():
    """A single very long comment forces the whole-body length cap (R1);
    the assembled document must still pass validate_raw_markdown end to
    end. sanitize_raw_body's own line-wrap path is covered directly by
    test_sanitize_wraps_overlong_lines -- both document types are now
    capped at 50,000 chars, well under the 200,000 line-wrap threshold, so
    a builder-produced document can no longer reach that path on its own."""
    item = {"children": [{"id": 1, "author": "bob", "text": "x" * 250_000, "children": []}]}
    doc = build_discussion_document(STORY, item)
    assert "hn_discussion_body_truncated: true" in doc
    assert validate_raw_markdown(doc) == []


def test_discussion_document_body_cap_flag_false_when_under_cap():
    item = {"children": [
        {"id": 1, "author": "bob", "text": "Root claim.", "children": [
            {"id": 2, "author": "carol", "text": "I disagree.", "children": []}
        ]}
    ]}
    doc = build_discussion_document(STORY, item)
    assert "hn_discussion_body_truncated: false" in doc


def test_discussion_document_over_50000_chars_is_capped_and_flagged():
    """Mirrors the article-side cap (I1): the search backends compared in
    sub-project 5 disagree about what exists past 50,000 chars, so a
    discussion document must not be allowed past it either."""
    item = {"children": [
        {"id": i, "author": "u", "text": "word " * 3000, "children": []}
        for i in range(1, 6)
    ]}
    doc = build_discussion_document(STORY, item)
    assert "hn_discussion_body_truncated: true" in doc
    assert len(doc) < 51_500  # 50,000-char body cap + frontmatter overhead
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


def test_points_is_coerced_to_int():
    story = dict(STORY, points=170.0)  # Algolia always sends an int; be defensive anyway
    doc = build_article_document(story, "<p>x</p>", {}, "ok")
    assert "hn_points: 170" in doc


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


def test_article_fetch_truncation_flag_is_recorded():
    doc = build_article_document(STORY, "<p>Body text here.</p>", {"truncated": True}, "ok")
    assert "hn_article_truncated: true" in doc


def test_article_fetch_truncation_flag_defaults_false():
    doc = build_article_document(STORY, "<p>Body text here.</p>", {}, "ok")
    assert "hn_article_truncated: false" in doc


def test_article_body_is_capped_at_50000_chars_and_flagged():
    long_html = "<p>" + ("word " * 20_000) + "</p>"  # ~100,000 chars, well over the cap
    doc = build_article_document(STORY, long_html, {}, "ok")
    assert "hn_article_body_truncated: true" in doc
    assert len(doc) < 60_000  # frontmatter + headers stay well under the 50k body cap + slack
    assert validate_raw_markdown(doc) == []


def test_article_body_under_cap_is_not_flagged():
    doc = build_article_document(STORY, "<p>Short body.</p>", {}, "ok")
    assert "hn_article_body_truncated: false" in doc


def test_story_text_used_when_article_not_fetched():
    """A no_url Ask HN / Show HN post has no article.html at all; its own
    submitter text is the article, not boilerplate."""
    story = dict(STORY, url="", story_text="Ask HN: <p>What editor do you use and why?")
    doc = build_article_document(story, None, {}, "no_url")
    assert "What editor do you use and why?" in doc
    assert "was not retrieved" not in doc
    assert validate_raw_markdown(doc) == []


def test_story_text_ignored_when_article_extracted_ok():
    """A story with both a URL and story_text (e.g. Show HN with a blurb)
    keeps the real fetched article; story_text does not overwrite it."""
    story = dict(STORY, story_text="Hi HN, I built this thing, check it out.")
    long_html = "<p>" + ("Real article body. " * 30) + "</p>"
    doc = build_article_document(story, long_html, {}, "ok")
    assert "Real article body." in doc
    assert "Hi HN, I built this thing" not in doc


def test_binary_article_body_gets_fallback_not_dumped():
    """A body that is HTTP 200 text/html but actually non-text bytes (e.g.
    Brotli-compressed content urllib never decompressed) must not be dumped
    into the corpus as if it were article prose."""
    binary_html = "\x01\x02\x03\x04\x05\x06\x07\x08" * 300
    doc = build_article_document(STORY, binary_html, {}, "ok")
    assert "hn_fetch_status: binary_body" in doc
    assert "\x01" not in doc
    assert "was not retrieved" in doc.lower()
    assert validate_raw_markdown(doc) == []


def test_non_english_utf8_article_is_not_mistaken_for_binary():
    """Cyrillic/CJK/Arabic decode to ordinary printable Unicode letters, not
    the literal control bytes a truly binary body decodes into -- a naive
    byte-level ASCII check would misflag this as binary; the printable-ratio
    check must not."""
    html = "<p>" + ("Статья на русском языке о технологиях и науке. " * 30) + "</p>"
    doc = build_article_document(STORY, html, {}, "ok")
    assert "hn_fetch_status: ok" in doc
    assert "Статья" in doc
    assert validate_raw_markdown(doc) == []

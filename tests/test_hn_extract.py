from benchmarks.hn.extract import extract_article_text


def test_drops_navigation_chrome():
    html = """
    <html><body>
      <nav><a href="/">Skip to main content</a><a href="/donate">Donate</a></nav>
      <p>The actual body of the article goes here and is reasonably long.</p>
      <footer>Copyright 2026</footer>
    </body></html>
    """
    text = extract_article_text(html)
    assert "Skip to main content" not in text
    assert "Donate" not in text
    assert "Copyright 2026" not in text
    assert "actual body of the article" in text


def test_prefers_longest_article_block_not_first():
    short = "<article>A reader comment.</article>"
    long_body = "<article>" + ("The real article body. " * 60) + "</article>"
    text = extract_article_text(f"<html><body>{short}{long_body}</body></html>")
    assert "The real article body." in text
    assert "A reader comment." not in text


def test_ignores_tiny_article_blocks():
    # Under the 500-char floor, keep the whole page rather than a stub.
    html = "<html><body><article>tiny</article><p>" + ("Body text. " * 80) + "</p></body></html>"
    text = extract_article_text(html)
    assert "Body text." in text


def test_unescapes_entities_and_collapses_blank_runs():
    text = extract_article_text("<p>Tom &amp; Jerry</p><p></p><p></p><p>Next</p>")
    assert "Tom & Jerry" in text
    assert "\n\n\n" not in text


def test_strips_script_and_style_content():
    html = "<html><script>var secret=1;</script><style>.a{color:red}</style><p>Visible text here.</p></html>"
    text = extract_article_text(html)
    assert "secret" not in text
    assert "color:red" not in text
    assert "Visible text here." in text


def test_empty_input_returns_empty_string():
    assert extract_article_text("") == ""


def test_unterminated_script_dropped_when_truncated():
    html = "<html><body><p>Real article text.</p><script>self.__next_f.push(['leak-payload']);"
    text = extract_article_text(html, truncated=True)
    assert "leak-payload" not in text
    assert "Real article text." in text


def test_unclosed_script_left_alone_when_not_truncated():
    """The ``truncated`` flag gates the cut: without it (the default), an
    unclosed <script> is left alone rather than risking a cut into a
    well-formed page. Real pages regularly contain an unclosed-looking
    <script> from a JS string literal (e.g. ``document.write('<script...')``)
    even though nothing was actually truncated — cutting unconditionally
    would clip real article text on those pages (see module docstring)."""
    html = (
        "<html><body><p>Real article text.</p>"
        "<script>document.write('<script src=\"x.js\">');</script>"
        "<p>More real text after the script.</p></body></html>"
    )
    text = extract_article_text(html)
    assert "Real article text." in text
    assert "More real text after the script." in text

"""post_ingest's provenance must survive in frontmatter, not fall into the body.

`_inject_merged_frontmatter` appended the ``llm_wiki_*`` block as a SECOND
``---`` block whenever the ingested document already carried author
frontmatter. Two adjacent blocks are two YAML documents: a frontmatter parser
reads the first and treats the rest as body, so the security verdict, the
content hash and the tags that post_ingest had just computed were invisible to
every downstream consumer -- including this repo's own
``parse_wiki_frontmatter``. The scan ran, wrote its result, and nothing could
read it.

Found by ingesting HN corpus documents, which carry their own frontmatter.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from lib.ingest_finish import _build_llm_wiki_frontmatter, _inject_merged_frontmatter
from lib.wiki_schema import parse_wiki_frontmatter

AUTHORED = '---\nhn_story_id: 49112744\nhn_title: "A story"\n---\n\n# Body\n\ntext\n'
PLAIN = "# Body\n\ntext\n"
FM = _build_llm_wiki_frontmatter(
    {"prompt_injection": "low_risk", "signals": []},
    ["hn", "discussion"],
    "auto",
    "sha256:abc123",
)


def _fm_keys(doc: str) -> dict:
    return parse_wiki_frontmatter(doc)[0]


def test_provenance_is_readable_when_document_has_author_frontmatter():
    keys = _fm_keys(_inject_merged_frontmatter(AUTHORED, FM))
    assert "llm_wiki_security" in keys
    assert "llm_wiki_tags" in keys
    assert "llm_wiki_content_hash" in keys


def test_author_frontmatter_is_preserved():
    keys = _fm_keys(_inject_merged_frontmatter(AUTHORED, FM))
    assert keys["hn_story_id"] == 49112744
    assert keys["hn_title"] == "A story"


def test_single_frontmatter_block_is_emitted():
    # Exactly two delimiters — a third would mean a second YAML document, which
    # is the defect. The closing one must follow every provenance key.
    lines = _inject_merged_frontmatter(AUTHORED, FM).split("\n")
    delimiters = [i for i, line in enumerate(lines) if line == "---"]
    assert len(delimiters) == 2
    assert delimiters[0] == 0
    last_key = max(i for i, line in enumerate(lines) if line.startswith("llm_wiki_"))
    assert last_key < delimiters[1]


def test_body_is_not_polluted_with_provenance():
    body = parse_wiki_frontmatter(_inject_merged_frontmatter(AUTHORED, FM))[1]
    assert "llm_wiki_security" not in body
    assert body.lstrip().startswith("# Body")


def test_document_without_author_frontmatter_still_gets_provenance():
    keys = _fm_keys(_inject_merged_frontmatter(PLAIN, FM))
    assert "llm_wiki_content_hash" in keys


def test_empty_block_leaves_document_untouched():
    assert _inject_merged_frontmatter(AUTHORED, "") == AUTHORED


def test_unterminated_author_frontmatter_does_not_lose_provenance():
    # Malformed input: opening --- with no close. Provenance must still land.
    assert "llm_wiki_content_hash" in _inject_merged_frontmatter("---\nbroken\n", FM)

from __future__ import annotations

from pathlib import Path

from lib.agent_diary import append_diary, read_diary


def test_hostile_agent_id_cannot_inject_frontmatter(tmp_path: Path) -> None:
    path = append_diary(tmp_path, "ev\nllm_wiki_tags: [x]\ninjected: yes", "first")
    head = path.read_text(encoding="utf-8").split("---")[1].strip().splitlines()
    assert [line.split(":")[0] for line in head] == ["title", "llm_wiki_tags"]


def test_appends_keep_earlier_entries(tmp_path: Path) -> None:
    append_diary(tmp_path, "agent", "one")
    append_diary(tmp_path, "agent", "two", source="hook")
    text = read_diary(tmp_path, "agent")
    assert text.index("one") < text.index("two")
    assert "(hook)" in text

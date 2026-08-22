"""docs/SLASH-COMMANDS.md calls itself "Index (all commands)" — so it must be one.

`commands/compile.md` was added and the index was never updated, so the file that
users read as the command list was missing a shipped command. Nothing compared
the two sets.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
INDEX = REPO / "docs" / "SLASH-COMMANDS.md"
COMMANDS_DIR = REPO / "commands"

# Names the index links that deliberately have no commands/<name>.md file.
ALIAS_ROWS = {
    # Documented in the index itself: use /llm-wiki:setup or load the skill.
    "wiki-setup",
}


def _indexed() -> set[str]:
    return set(re.findall(r"commands/([a-z0-9-]+)\.md", INDEX.read_text(encoding="utf-8")))


def _on_disk() -> set[str]:
    return {p.stem for p in COMMANDS_DIR.glob("*.md")}


def test_index_exists_and_is_nonempty() -> None:
    assert INDEX.is_file()
    assert _indexed(), "no command links found in the index"


def test_every_command_file_appears_in_the_index() -> None:
    missing = sorted(_on_disk() - _indexed())
    assert not missing, (
        "commands/ files absent from docs/SLASH-COMMANDS.md: " + ", ".join(missing)
    )


def test_index_does_not_link_nonexistent_commands() -> None:
    ghosts = sorted(_indexed() - _on_disk() - ALIAS_ROWS)
    assert not ghosts, (
        "index links commands/<name>.md that do not exist: " + ", ".join(ghosts)
    )


def test_alias_allowlist_is_still_needed() -> None:
    """Stops the allowlist outliving the aliases it excuses."""
    stale = sorted(a for a in ALIAS_ROWS if a in _on_disk())
    assert not stale, f"allowlist names commands that now exist: {stale}"

"""docs/index.html is the public landing page — it hand-lists the command surface.

Two hand-maintained lists on that page, the slash-command catalog
(links to ``commands/<name>.md``) and the CLI reference (``llm-wiki <subcommand>``),
are compared against the real commands in both directions.

Sibling: ``tests/test_command_index.py`` does the same for ``docs/SLASH-COMMANDS.md``.
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SITE = REPO / "docs" / "index.html"
COMMANDS_DIR = REPO / "commands"

sys.path.insert(0, str(REPO / "scripts"))

SLASH_ALLOWLIST = {"wiki-setup"}

CLI_ALLOWLIST: set[str] = set()


def _html() -> str:
    return SITE.read_text(encoding="utf-8")


def _linked_slash_commands() -> set[str]:
    """Slash commands the page links as commands/<name>.md."""
    return set(re.findall(r"commands/([A-Za-z0-9_-]+)\.md", _html()))


def _command_files() -> set[str]:
    return {p.stem for p in COMMANDS_DIR.glob("*.md")}


def _listed_cli_subcommands() -> set[str]:
    """Subcommands the CLI reference lists as <dt><code>llm-wiki <name> …."""
    return set(re.findall(r"<dt><code>llm-wiki ([a-z0-9-]+)", _html()))


def _real_cli_subcommands() -> set[str]:
    from cli.parser import build_parser

    parser = build_parser()
    names: set[str] = set()
    for action in parser._subparsers._group_actions:
        names |= set(getattr(action, "choices", {}) or {})
    return names


def test_site_lists_some_commands() -> None:
    """Guards the regexes: an empty match set would make every other test vacuous."""
    assert SITE.is_file()
    assert _linked_slash_commands(), "no commands/<name>.md links found in docs/index.html"
    assert _listed_cli_subcommands(), "no CLI subcommands found in docs/index.html"
    assert _real_cli_subcommands(), "build_parser() exposed no subcommands"


def test_every_command_file_is_linked_from_the_site() -> None:
    missing = sorted(_command_files() - _linked_slash_commands())
    assert not missing, "commands/ files absent from docs/index.html: " + ", ".join(missing)


def test_site_does_not_link_nonexistent_commands() -> None:
    ghosts = sorted(_linked_slash_commands() - _command_files() - SLASH_ALLOWLIST)
    assert not ghosts, "docs/index.html links commands/<name>.md that do not exist: " + ", ".join(
        ghosts
    )


def test_every_cli_subcommand_is_listed_on_the_site() -> None:
    missing = sorted(_real_cli_subcommands() - _listed_cli_subcommands() - CLI_ALLOWLIST)
    assert not missing, "CLI subcommands absent from docs/index.html: " + ", ".join(missing)


def test_site_does_not_list_nonexistent_cli_subcommands() -> None:
    ghosts = sorted(_listed_cli_subcommands() - _real_cli_subcommands())
    assert not ghosts, "docs/index.html lists subcommands the CLI does not have: " + ", ".join(
        ghosts
    )


def test_allowlists_are_still_needed() -> None:
    """Stops an allowlist outliving the exception it excuses."""
    stale_slash = sorted(SLASH_ALLOWLIST & _command_files())
    assert not stale_slash, f"SLASH_ALLOWLIST names commands that now exist: {stale_slash}"
    stale_cli = sorted(CLI_ALLOWLIST & _listed_cli_subcommands())
    assert not stale_cli, f"CLI_ALLOWLIST names subcommands already listed: {stale_cli}"


def test_command_list_styling_hooks_are_intact() -> None:
    """docs/css/style.css targets these classes; renaming them silently unstyles the lists."""
    html = _html()
    assert 'class="commands-dl slash-commands-dl"' in html
    assert re.search(r'class="commands-dl"', html)


def _site_command_descriptions() -> dict[str, str]:
    """Map slash-command name to the <dd> text under its linked <dt>."""
    pattern = r'<dt><a href="[^"]*commands/([A-Za-z0-9_-]+)\.md">.*?</dt>\s*<dd>(.*?)</dd>'
    return {name: html.unescape(text).strip() for name, text in re.findall(pattern, _html(), re.S)}


def _frontmatter_description(name: str) -> str:
    text = (COMMANDS_DIR / f"{name}.md").read_text(encoding="utf-8")
    match = re.search(r"^description:\s*(.+)$", text, re.M)
    assert match, f"commands/{name}.md has no description"
    return match.group(1).strip()


def test_site_descriptions_match_command_frontmatter() -> None:
    """Each catalog blurb is the command's frontmatter description, or a leading part of it."""
    stale = [
        name
        for name, blurb in sorted(_site_command_descriptions().items())
        if not _frontmatter_description(name).startswith(blurb)
    ]
    assert not stale, "docs/index.html descriptions drifted from commands/*.md: " + ", ".join(stale)


def test_site_python_requirement_matches_pyproject() -> None:
    requires = re.search(
        r'requires-python\s*=\s*">=(\d+\.\d+)"', (REPO / "pyproject.toml").read_text()
    )
    assert requires, "pyproject.toml has no requires-python lower bound"
    assert f"Python {requires.group(1)} or newer" in _html()

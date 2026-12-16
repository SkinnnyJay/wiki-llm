"""Names and helpers shared by the top-level scripts and the MCP protocol package."""

from __future__ import annotations

import sys

from lib import choices, environment, fields, layout, text_formats

ENCODING = text_formats.UTF8
MAIN_MODULE = text_formats.MAIN_MODULE
PLUGIN_NAME = layout.PLUGIN_NAME
TRUTHY_VALUES = ("1", text_formats.TRUE_TEXT, "yes")
VAULT_ENV = environment.VAULT_ENV
VAULT_FLAG = "--vault"
CONFIG_FILE = layout.CONFIG_FILE
WIKI_DIR = layout.WIKI
STORE_TRUE = choices.STORE_TRUE

NAME_KEY = fields.NAME
TYPE_KEY = "type"
DESCRIPTION_KEY = fields.DESCRIPTION
MESSAGE_KEY = fields.MESSAGE
COMMAND_KEY = "command"


def report_written(path: object) -> None:
    print(f"{text_formats.WROTE_PREFIX}{path}", file=sys.stderr)

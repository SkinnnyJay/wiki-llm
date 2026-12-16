"""Names and helpers shared by the top-level scripts and the MCP protocol package."""

from __future__ import annotations

import sys

ENCODING = "utf-8"
MAIN_MODULE = "__main__"
PLUGIN_NAME = "llm-wiki"
TRUTHY_VALUES = ("1", "true", "yes")
VAULT_ENV = "LLM_WIKI_VAULT"
VAULT_FLAG = "--vault"
CONFIG_FILE = "config.json"
WIKI_DIR = "wiki"
STORE_TRUE = "store_true"

NAME_KEY = "name"
TYPE_KEY = "type"
DESCRIPTION_KEY = "description"
MESSAGE_KEY = "message"
COMMAND_KEY = "command"


def report_written(path: object) -> None:
    print(f"Wrote {path}", file=sys.stderr)

"""Values several CLI commands agree on."""

from __future__ import annotations

from lib import choices, environment, layout, text_formats

from cli import keys, words

ENCODING = text_formats.UTF8
DECODE_ERRORS = text_formats.DECODE_REPLACE
LOOPBACK_HOST = text_formats.LOOPBACK_HOST
HTTP_SERVER_MODULE = "http.server"

APP_NAME = layout.PLUGIN_NAME
CONFIG_FILE = layout.CONFIG_FILE
TMP_DIR = layout.TMP_DIR
SCRIPTS_DIR = layout.SCRIPTS_DIR
TAGS_INDEX_NAME = layout.TAGS_INDEX_FILE
KNOWLEDGE_TESTS_NAME = "knowledge-tests.json"
VAULT_ENV = environment.VAULT_ENV

DEFAULT_PERSONA_NAME = text_formats.DEFAULT_PERSONA_NAME
DEFAULT_DIFF_REF = "HEAD~1"
SEARCH_BACKENDS = (choices.FTS5, keys.GREP, choices.CHROMADB, choices.HYBRID)
DEFAULT_SEARCH_BACKEND = SEARCH_BACKENDS[0]
KG_BACKENDS = (choices.JSON_FORMAT, "sqlite")
DEFAULT_KG_BACKEND = KG_BACKENDS[0]

# lib.background_service states
STATUS_RUNNING = "running"
STATUS_STALE = "stale"
STATUS_FOREIGN_PORT = "foreign_port"

WIKI_DIR = words.WIKI
DEFAULT_LOG_COUNT = 20


def http_url(host: str, port: int) -> str:
    return f"http://{host}:{port}/"

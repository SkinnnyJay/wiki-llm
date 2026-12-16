"""Values several CLI commands agree on."""

from __future__ import annotations

from cli import keys, words

ENCODING = "utf-8"
DECODE_ERRORS = "replace"
LOOPBACK_HOST = "127.0.0.1"
HTTP_SERVER_MODULE = "http.server"

APP_NAME = "llm-wiki"
CONFIG_FILE = "config.json"
TMP_DIR = ".tmp"
SCRIPTS_DIR = "scripts"
TAGS_INDEX_NAME = ".tags.json"
KNOWLEDGE_TESTS_NAME = "knowledge-tests.json"
VAULT_ENV = "LLM_WIKI_VAULT"

DEFAULT_PERSONA_NAME = "Gennie"
DEFAULT_DIFF_REF = "HEAD~1"
SEARCH_BACKENDS = ("fts5", keys.GREP, "chromadb", "hybrid")
DEFAULT_SEARCH_BACKEND = SEARCH_BACKENDS[0]
KG_BACKENDS = ("json", "sqlite")
DEFAULT_KG_BACKEND = KG_BACKENDS[0]

# lib.background_service states
STATUS_RUNNING = "running"
STATUS_STALE = "stale"
STATUS_FOREIGN_PORT = "foreign_port"

WIKI_DIR = words.WIKI
DEFAULT_LOG_COUNT = 20


def http_url(host: str, port: int) -> str:
    return f"http://{host}:{port}/"

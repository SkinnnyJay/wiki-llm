"""Names shared by the MCP handlers, tool specs and runtime state."""

from __future__ import annotations

from lib import choices, config_keys, layout

CONFIG_FILE = layout.CONFIG_FILE
TMP_DIR = layout.TMP_DIR
KNOWLEDGE_TESTS_FILE = "knowledge-tests.json"

BACKEND_KEY = config_keys.BACKEND
BENCHMARK_KEY = config_keys.BENCHMARK
KG_KEY = config_keys.KNOWLEDGE_GRAPH
COMPILE_GATE = "compile_enabled"
FULL_MODE = choices.FULL
READ_ONLY_MODE = "read_only"
FTS5 = choices.FTS5

PATH_ESCAPES_VAULT = "Path escapes vault"
BENCHMARK_LLM_ENV = "LLM_WIKI_BENCHMARK_LLM"

SUITE_LME = "lme"
SUITE_LONGMEMEVAL = "longmemeval"
SUITE_LOCOMO = "locomo"
SUITE_CONVOMEM = "convomem"

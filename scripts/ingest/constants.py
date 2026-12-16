"""Names shared by the ingest package and the MCP server. Imports nothing."""

from __future__ import annotations

from lib import choices, config_keys, fields, layout, text_formats

TEXT_ENCODING = text_formats.UTF8
DECODE_ERRORS = text_formats.DECODE_REPLACE
UNKNOWN = text_formats.UNKNOWN
MARKDOWN_GLOB = layout.MARKDOWN_GLOB
TAGS_INDEX_FILE = layout.TAGS_INDEX_FILE
WIKI_DIR = layout.WIKI
OUTPUTS_DIR = layout.OUTPUTS_DIR

INTEGRATIONS_KEY = config_keys.INTEGRATIONS
API_KEY_ENV_KEY = "api_key_env"
ENABLED_KEY = config_keys.ENABLED
PATH_KEY = fields.PATH
OUT_FLAG = choices.FLAG_OUT

FILE_ADAPTER_ID = choices.FILE
PDF_MARKER_ADAPTER_ID = "pdf-marker"

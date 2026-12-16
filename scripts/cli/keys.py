"""Names shared by the CLI: argparse attributes, config keys and record fields."""

from __future__ import annotations

from lib import choices, config_keys, fields

# argparse namespace attributes
ADAPTER = "adapter"
AUTOFIX = "autofix"
DRY_RUN = "dry_run"
ENTITY = "entity"
FILE = choices.FILE
FORCE = "force"
GREP = choices.GREP
JSON_OUT = "json_out"
KEY_VALUE = "key_value"
LIMIT = "limit"
MESSAGE = fields.MESSAGE
META = "meta"
NOTES = fields.NOTES
PATH = fields.PATH
PHASE = "phase"
SCHEMA = "schema"
SESSION_FILTER = "session_filter"
SESSION_ID = "session_id"
SINCE = "since"
SOURCE = fields.SOURCE
TAGS = "tags"
VALID_FROM = "valid_from"
VALUE = fields.VALUE
VAULT = "vault"

# knowledge graph triples
SUBJECT = fields.SUBJECT
PREDICATE = fields.PREDICATE
OBJECT = "object"
OBJECTS = "objects"
VALID_UNTIL = "valid_until"

# config.json sections and keys
BACKEND = config_keys.BACKEND
BENCHMARK = config_keys.BENCHMARK
COMPILE = "compile"
COMPRESS_METHOD = "compress_method"
ENABLED = config_keys.ENABLED
GRAPH = "graph"
HOST = fields.HOST
INGESTION_SECURITY = "ingestion_security"
INTEGRATIONS = config_keys.INTEGRATIONS
KNOWLEDGE_GRAPH = config_keys.KNOWLEDGE_GRAPH
NAME = fields.NAME
OG_BASE_URL = "og_base_url"
PERSONA = config_keys.PERSONA
PORT = "port"
RESEARCH_LOOP = "research_loop"
SEARCH = "search"
SEARCH_BACKEND = config_keys.SEARCH_BACKEND
VIEWER = config_keys.VIEWER

# result and report fields
DELETED = "deleted"
ERROR = fields.ERROR
ISSUES = fields.ISSUES
REPORT_PATH = "report_path"

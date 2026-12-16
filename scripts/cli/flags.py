"""Option strings and metavars that more than one command declares or passes on."""

from __future__ import annotations

from lib import choices

CURRENT = "--current"
DRY_RUN = "--dry-run"
FORCE = "--force"
HOST = "--host"
JSON = choices.FLAG_JSON
KEY = "--key"
LIMIT = choices.FLAG_LIMIT
OUT = choices.FLAG_OUT
PORT = "--port"
SCHEMA = "--schema"
SESSION_ID = "--session-id"
SINCE = "--since"
TAG = "--tag"
TAGS = "--tags"
VAULT = "--vault"

PATH_METAVAR = "PATH"

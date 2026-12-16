"""Words the CLI accepts on the command line: subcommands, choices and verbs."""

from __future__ import annotations

from lib import choices, fields, layout

ADD = "add"
ANALYZE = "analyze"
AUTOFIXED = "autofixed"
CHECK = "check"
CLEAR = "clear"
COMPARE = "compare"
CONFLICTS = "conflicts"
DIFF = "diff"
HISTORY = "history"
INIT = "init"
INVALIDATE = "invalidate"
KNOWLEDGE = choices.KNOWLEDGE
LIFECYCLE = "lifecycle"
LINKS = choices.LINKS
LIST = "list"
LLM_CLEANED = "llm_cleaned"
LOG = "log"
MEMORY = choices.MEMORY
NOTED = "noted"
PRUNE = choices.PRUNE
QUERY = fields.QUERY
REBUILD = "rebuild"
RECALL = "recall"
RECORD = "record"
REPORT = "report"
RUN = "run"
SAVE = "save"
SET_KEY = "set-key"
SHOW = "show"
SNAPSHOT = "snapshot"
START = "start"
STATS = "stats"
STATUS = "status"
SUITES = "suites"
SUMMARY = "summary"
TIMELINE = "timeline"
VALIDATE = choices.VALIDATE
VALIDATED = "validated"
WIKI = layout.WIKI
WIZARD = "wizard"
STDIO = "stdio"

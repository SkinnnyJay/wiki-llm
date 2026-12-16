"""The closed sets of values the CLI accepts."""

from __future__ import annotations

from cli import words

SearchScope = str
SEARCH_SCOPES: tuple[SearchScope, ...] = ("all", words.WIKI, "raw", words.MEMORY)
GraphMode = str
GRAPH_MODES: tuple[GraphMode, ...] = (
    words.LINKS,
    words.KNOWLEDGE,
)
KnowledgeGraphCommand = str
KNOWLEDGE_GRAPH_COMMANDS: tuple[KnowledgeGraphCommand, ...] = (
    words.ADD,
    words.QUERY,
    words.INVALIDATE,
    words.TIMELINE,
    words.STATS,
    words.REBUILD,
    words.CONFLICTS,
)
MemoryCommand = str
MEMORY_COMMANDS: tuple[MemoryCommand, ...] = (
    words.SAVE,
    words.LOG,
    words.LIST,
    words.SHOW,
    words.RECALL,
    words.PRUNE,
)
MetricsCommand = str
METRICS_COMMANDS: tuple[MetricsCommand, ...] = (
    words.RECORD,
    words.QUERY,
    words.STATS,
    words.CLEAR,
    words.REPORT,
    words.SUMMARY,
)
BenchmarkCommand = str
BENCHMARK_COMMANDS: tuple[BenchmarkCommand, ...] = (
    words.RUN,
    words.SUITES,
    words.REPORT,
    words.HISTORY,
    words.COMPARE,
    words.ANALYZE,
)
IntegrationsCommand = str
INTEGRATIONS_COMMANDS: tuple[IntegrationsCommand, ...] = (
    words.STATUS,
    words.VALIDATE,
    words.WIZARD,
    words.SET_KEY,
)
RawAction = str
RAW_ACTIONS: tuple[RawAction, ...] = (
    words.VALIDATED,
    words.AUTOFIXED,
    words.LLM_CLEANED,
    words.NOTED,
)
GitCommand = str
GIT_COMMANDS: tuple[GitCommand, ...] = (
    words.INIT,
    words.STATUS,
    words.LOG,
    words.DIFF,
    words.SNAPSHOT,
    words.QUERY,
    words.LIFECYCLE,
)

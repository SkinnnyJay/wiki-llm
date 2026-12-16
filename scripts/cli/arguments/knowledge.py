"""Arguments for the knowledge graph and session memory."""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from cli import keys, words
from cli.arguments.choices import (
    KNOWLEDGE_GRAPH_COMMANDS,
    MEMORY_COMMANDS,
    KnowledgeGraphCommand,
    MemoryCommand,
)
from cli.arguments.readers import _optional_bool, _optional_int, _optional_text, _required_text


@dataclass(frozen=True)
class KnowledgeGraphArgs:
    vault: str | None
    command: KnowledgeGraphCommand
    subject: str | None
    predicate: str | None
    object_value: str | None
    valid_from: str | None
    source: str | None
    entity: str | None
    as_of: str | None
    ended: str | None
    json_out: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> KnowledgeGraphArgs:
        command = _required_text(args, "kg_sub")
        if command not in KNOWLEDGE_GRAPH_COMMANDS:
            raise ValueError(f"kg_sub must be one of: {', '.join(KNOWLEDGE_GRAPH_COMMANDS)}")
        return cls(
            vault=_optional_text(args, keys.VAULT),
            command=command,
            subject=_optional_text(args, keys.SUBJECT),
            predicate=_optional_text(args, keys.PREDICATE),
            object_value=_optional_text(args, keys.OBJECT),
            valid_from=_optional_text(args, keys.VALID_FROM),
            source=_optional_text(args, keys.SOURCE),
            entity=_optional_text(args, keys.ENTITY),
            as_of=_optional_text(args, "as_of"),
            ended=_optional_text(args, "ended"),
            json_out=_optional_bool(args, keys.JSON_OUT) or False,
        )


@dataclass(frozen=True)
class MemoryArgs:
    vault: str | None
    command: MemoryCommand
    session_id: str | None
    current: bool
    summary: str | None
    compact_summary: str | None
    tags: str | None
    metadata: str | None
    message_preview: str | None
    message_preview_file: str | None
    session_filter: str | None
    tag: str | None
    json_out: bool
    session_id_arg: str | None
    query: str | None
    limit: int | None
    older_than: int | None
    keep: int | None
    dry_run: bool

    @classmethod
    def from_namespace(cls, args: argparse.Namespace) -> MemoryArgs:
        command = _required_text(args, "memory_sub")
        if command not in MEMORY_COMMANDS:
            raise ValueError(f"memory_sub must be one of: {', '.join(MEMORY_COMMANDS)}")
        return cls(
            vault=_optional_text(args, keys.VAULT),
            command=command,
            session_id=_optional_text(args, keys.SESSION_ID),
            current=_optional_bool(args, "current") or False,
            summary=_optional_text(args, words.SUMMARY),
            compact_summary=_optional_text(args, "compact_summary"),
            tags=_optional_text(args, keys.TAGS),
            metadata=_optional_text(args, "metadata"),
            message_preview=_optional_text(args, "message_preview"),
            message_preview_file=_optional_text(args, "message_preview_file"),
            session_filter=_optional_text(args, keys.SESSION_FILTER),
            tag=_optional_text(args, "tag"),
            json_out=_optional_bool(args, keys.JSON_OUT) or False,
            session_id_arg=_optional_text(args, "session_id_arg"),
            query=_optional_text(args, words.QUERY),
            limit=_optional_int(args, keys.LIMIT),
            older_than=_optional_int(args, "older_than"),
            keep=_optional_int(args, "keep"),
            dry_run=_optional_bool(args, keys.DRY_RUN) or False,
        )

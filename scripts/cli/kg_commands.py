"""`llm-wiki kg`: knowledge graph subcommands."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.config_loader import load_config
from lib.paths import resolve_vault

from cli import keys
from cli.arguments import KnowledgeGraphArgs, required_text

USAGE = "Usage: llm-wiki kg {add|query|invalidate|timeline|stats|rebuild|conflicts}"
UNKNOWN_DATE = "?"


@dataclass(frozen=True)
class _KgContext:
    options: KnowledgeGraphArgs
    vault: Path
    cfg: dict[str, Any]
    kg: Any


def _required_triple(options: KnowledgeGraphArgs) -> tuple[str, str, str]:
    return (
        required_text(options.subject, keys.SUBJECT),
        required_text(options.predicate, keys.PREDICATE),
        required_text(options.object_value, keys.OBJECT),
    )


def _report_conflicts(ctx: _KgContext, triple: tuple[str, str, str]) -> bool:
    """Print active triples that contradict `triple`; true when any exist."""
    kg_cfg = ctx.cfg.get(keys.KNOWLEDGE_GRAPH) or {}
    if not bool(kg_cfg.get("fact_check_on_add", True)):
        return False
    from lib.fact_checker import conflicting_objects_for_predicate

    subject, predicate, object_value = triple
    conflicts = conflicting_objects_for_predicate(
        ctx.kg, subject, predicate, object_value, cfg=ctx.cfg
    )
    if not conflicts:
        return False
    print(
        "Conflict: active triple(s) already exist for "
        f"{subject} → {predicate} with different object(s):",
        file=sys.stderr,
    )
    for t in conflicts:
        print(f"  → {t.get('o')}  (id={t.get('id')})", file=sys.stderr)
    print(
        "Invalidate the old fact first, or set knowledge_graph.fact_check_on_add=false",
        file=sys.stderr,
    )
    return True


def _add(ctx: _KgContext) -> int:
    triple = _required_triple(ctx.options)
    if _report_conflicts(ctx, triple):
        return 1
    subject, predicate, object_value = triple
    try:
        tid = ctx.kg.add_triple(
            subject,
            predicate,
            object_value,
            valid_from=ctx.options.valid_from,
            source=ctx.options.source,
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"Added: {subject} → {predicate} → {object_value}  (id: {tid})")
    return 0


def _query(ctx: _KgContext) -> int:
    entity = required_text(ctx.options.entity, keys.ENTITY)
    results = ctx.kg.query_entity(entity, as_of=ctx.options.as_of)
    if ctx.options.json_out:
        from lib.emit import emit_json

        emit_json({"entity": entity, "facts": results, "count": len(results)})
        return 0
    if not results:
        print(f"No facts found for: {entity}")
        return 0
    for t in results:
        ended = f"  (ended {t[keys.VALID_UNTIL]})" if t.get(keys.VALID_UNTIL) else ""
        print(f"  {t['s']} → {t['p']} → {t['o']}  [{t.get(keys.VALID_FROM, UNKNOWN_DATE)}]{ended}")
    return 0


def _invalidate(ctx: _KgContext) -> int:
    subject, predicate, object_value = _required_triple(ctx.options)
    ok = ctx.kg.invalidate(subject, predicate, object_value, ended=ctx.options.ended)
    if ok:
        print(f"Invalidated: {subject} → {predicate} → {object_value}")
    else:
        print("No matching active triple found.", file=sys.stderr)
    return 1 if not ok else 0


def _timeline(ctx: _KgContext) -> int:
    entity = ctx.options.entity
    results = ctx.kg.timeline(entity)
    if not results:
        print("No facts." if not entity else f"No facts for: {entity}")
        return 0
    for t in results:
        ended = f" → ended {t[keys.VALID_UNTIL]}" if t.get(keys.VALID_UNTIL) else ""
        print(f"  [{t.get(keys.VALID_FROM, UNKNOWN_DATE)}] {t['s']} → {t['p']} → {t['o']}{ended}")
    return 0


def _stats(ctx: _KgContext) -> int:
    s = ctx.kg.stats()
    if ctx.options.json_out:
        from lib.emit import emit_json

        emit_json(s)
        return 0
    for k, v in s.items():
        print(f"  {k}: {v}")
    return 0


def _rebuild(ctx: _KgContext) -> int:
    from lib.knowledge_graph import rebuild_knowledge_graph

    result = rebuild_knowledge_graph(ctx.vault, ctx.cfg, backend=ctx.kg)
    if result.get("disabled"):
        print("Knowledge graph is disabled in config.json.", file=sys.stderr)
        return 1
    print(
        f"Rebuilt: {result.get('added', 0)} triples added, "
        f"{result.get('total_triples', 0)} total, {result.get('entities', 0)} entities"
    )
    return 0


def _conflicts(ctx: _KgContext) -> int:
    from lib.emit import emit_json
    from lib.fact_checker import find_predicate_conflicts

    conflicts = find_predicate_conflicts(list(ctx.kg.all_triples()))
    if ctx.options.json_out:
        rows = [
            {
                "subject": c[keys.SUBJECT],
                "predicate": c[keys.PREDICATE],
                "objects": c[keys.OBJECTS],
            }
            for c in conflicts
        ]
        emit_json({"count": len(conflicts), "conflicts": rows})
    else:
        if not conflicts:
            print("No predicate conflicts.")
            return 0
        print(f"{len(conflicts)} conflict(s):")
        for c in conflicts:
            print(f"  {c[keys.SUBJECT]} → {c[keys.PREDICATE]} → " + " | ".join(c[keys.OBJECTS]))
    return 1 if conflicts else 0


_HANDLERS: dict[str, Callable[[_KgContext], int]] = {
    "add": _add,
    "query": _query,
    "invalidate": _invalidate,
    "timeline": _timeline,
    "stats": _stats,
    "rebuild": _rebuild,
    "conflicts": _conflicts,
}


def cmd_kg(args: argparse.Namespace) -> int:
    from lib.knowledge_graph import get_kg_backend

    options = KnowledgeGraphArgs.from_namespace(args)
    vault = resolve_vault(override=options.vault)
    cfg = load_config(vault)
    ctx = _KgContext(options, vault, cfg, get_kg_backend(vault, cfg))
    handler = _HANDLERS.get(options.command)
    if handler is None:
        print(USAGE, file=sys.stderr)
        return 1
    return handler(ctx)

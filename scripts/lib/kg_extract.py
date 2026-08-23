"""What counts as a fact in a vault — stated once, for every KG backend.

`JSONFileKG.rebuild` and `SQLiteKG.rebuild` were the same ~155-line algorithm
written twice: same wikilink regex, same three predicate passes (tagged /
links_to / mentions), same entity-detection config read, same existing-id guard.
Only *persistence* differs between the backends; extraction does not, yet
`KGBackend.rebuild(vault)` declared it a backend responsibility.

The duplication had already drifted. The JSON copy registered entities on every
encounter, while the SQLite copy registered them only when the triple was new, so
`stats()["entities"]` disagreed between backends after a second rebuild of an
unchanged vault.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")


@dataclass(frozen=True)
class VaultFact:
    """One (subject, predicate, object) triple and the page it came from."""

    s: str
    p: str
    o: str
    source: str


def iter_vault_facts(vault: Path, cfg: dict[str, Any] | None = None) -> Iterator[VaultFact]:
    """Yield every fact derivable from the vault's markdown, best-effort.

    Order is stable: tags, then wikilinks, then detected entities, per page in
    the order `_walk_vault_md` returns them.
    """
    from lib.entity_aliases import canonicalize_entity
    from lib.search import _parse_frontmatter, _tags_for_file, _walk_vault_md

    cfg = cfg or {}
    kg_cfg = cfg.get("knowledge_graph") or {}
    detect_entities = bool(kg_cfg.get("entity_detection", True))

    for rel, text in _walk_vault_md(vault):
        fm, body = _parse_frontmatter(text)
        page_name = canonicalize_entity(Path(rel).stem, cfg)

        for tag in _tags_for_file(fm):
            tag_c = canonicalize_entity(str(tag), cfg)
            if tag_c:
                yield VaultFact(page_name, "tagged", tag_c, rel)

        for match in WIKILINK_RE.finditer(body):
            target = canonicalize_entity(match.group(1).strip(), cfg)
            if target:
                yield VaultFact(page_name, "links_to", target, rel)

        if detect_entities:
            from lib.entity_detector import extract_entities

            for ent in extract_entities(body, cfg=cfg):
                ent_c = canonicalize_entity(ent, cfg)
                if ent_c and ent_c != page_name:
                    yield VaultFact(page_name, "mentions", ent_c, rel)

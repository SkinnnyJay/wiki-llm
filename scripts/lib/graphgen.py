"""On-demand D3 graph bundles (link view + knowledge / component clustering)."""

from __future__ import annotations

import json
import shutil
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lib.choices import GRAPH, KNOWLEDGE, LINKS
from lib.config_keys import PERSONA
from lib.fields import EDGES, KIND, NAME, NODES, PATH, SOURCE, TARGET, TITLE
from lib.layout import TAGS_INDEX_FILE, TEMPLATES_DIR, WIKI
from lib.paths import plugin_root
from lib.sitegen import collect_wiki
from lib.text_formats import DEFAULT_PERSONA_NAME, UTF8


def _valid_edges(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ids = {n["id"] for n in nodes}
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for e in edges:
        s, t = e.get(SOURCE), e.get(TARGET)
        if not isinstance(s, str) or not isinstance(t, str):
            continue
        if s not in ids or t not in ids or s == t:
            continue
        key: tuple[str, str] = (s, t) if s <= t else (t, s)
        if key in seen:
            continue
        seen.add(key)
        out.append({"source": s, "target": t, "kind": e.get(KIND, "link")})
    return out


def _undirected_degrees(node_ids: set[str], edges: list[dict[str, Any]]) -> dict[str, int]:
    deg = {n: 0 for n in node_ids}
    for e in edges:
        deg[e[SOURCE]] = deg.get(e[SOURCE], 0) + 1
        deg[e[TARGET]] = deg.get(e[TARGET], 0) + 1
    return deg


def _connected_components(node_ids: set[str], pairs: list[tuple[str, str]]) -> list[list[str]]:
    parent = {n: n for n in node_ids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra == rb:
            return
        if ra < rb:
            parent[rb] = ra
        else:
            parent[ra] = rb

    for a, b in pairs:
        if a in parent and b in parent:
            union(a, b)

    buckets: dict[str, list[str]] = defaultdict(list)
    for n in node_ids:
        buckets[find(n)].append(n)
    groups = [sorted(members) for members in buckets.values()]
    groups.sort(key=lambda g: (-len(g), g[0]))
    return groups


def _cluster_metadata(
    groups: list[list[str]],
    id_to_title: dict[str, str],
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    node_cluster: dict[str, int] = {}
    summaries: list[dict[str, Any]] = []
    for idx, members in enumerate(groups):
        titles = [id_to_title.get(m, m) for m in members[:5]]
        summaries.append(
            {
                "id": idx,
                "size": len(members),
                "sample_title": titles[0] if titles else members[0],
                "titles_preview": titles,
            }
        )
        for m in members:
            node_cluster[m] = idx
    return node_cluster, summaries


def _curated_edges(wiki_dir: Path, index: dict) -> list[dict]:
    edges: list[dict] = []
    if not wiki_dir.exists():
        return edges
    for tag, paths in index.items():
        for candidate in [wiki_dir / f"{tag}.md", wiki_dir / "topics" / f"{tag}.md"]:
            if candidate.exists():
                wiki_id = candidate.relative_to(wiki_dir).as_posix()
                edges.extend(
                    {"source": raw_path, "target": wiki_id, "kind": "curated_by"}
                    for raw_path in paths
                )
                break
    return edges


def _collect_tag_edges(vault: Path, cfg: dict) -> tuple[list[dict], list[dict]]:
    """
    Build extra nodes and edges from raw/.tags.json.
    Respects graph config: tag_edges, include_raw_nodes, curated_by_edges.
    Returns (raw_nodes, tag_edges) — both empty if tag_edges disabled.
    """
    graph_cfg = cfg.get(GRAPH) or {}
    if not graph_cfg.get("tag_edges", True):
        return [], []

    include_raw = graph_cfg.get("include_raw_nodes", True)
    include_curated = graph_cfg.get("curated_by_edges", True)

    index = _load_tag_index(vault / "raw" / TAGS_INDEX_FILE)

    all_raw: set[str] = set()
    for paths in index.values():
        if isinstance(paths, list):
            all_raw.update(str(p) for p in paths)

    raw_nodes = (
        [{"id": p, "path": p, "title": Path(p).stem, "kind": "raw"} for p in sorted(all_raw)]
        if include_raw
        else []
    )

    edges = _shared_tag_edges(index)
    if include_curated:
        edges.extend(_curated_edges(vault / WIKI, index))

    return raw_nodes, edges


def _load_tag_index(tags_path: Path) -> dict:
    from lib.json_index import CorruptIndexError, load_json_object

    try:
        index = load_json_object(tags_path, default_if_missing={})
    except CorruptIndexError:
        raise
    if not isinstance(index, dict):
        raise CorruptIndexError(tags_path, "tags index root must be a JSON object")
    return index


def _shared_tag_edges(index: dict) -> list[dict]:
    """One edge between every pair of raw files that share a tag."""
    edges: list[dict] = []
    for tag, paths in index.items():
        if not isinstance(paths, list):
            continue
        for i, a in enumerate(paths):
            for b in paths[i + 1 :]:
                edges.append({"source": a, "target": b, "kind": f"tag:{tag}"})
    return edges


def _assign_clusters(
    slim: list[dict[str, Any]],
    mode: str,
    pairs: list[tuple[str, str]],
    degrees: dict[str, int],
    id_to_title: dict[str, str],
) -> list[dict[str, Any]]:
    """Stamp each node's cluster and degree; return cluster metadata (knowledge mode)."""
    clusters: list[dict[str, Any]] = []
    mapping: dict[str, int] = {}
    if mode == KNOWLEDGE and slim:
        groups = _connected_components({n["id"] for n in slim}, pairs)
        mapping, clusters = _cluster_metadata(groups, id_to_title)
    for n in slim:
        n["cluster"] = mapping[n["id"]] if mapping else 0
        n["degree"] = degrees.get(n["id"], 0)
    return clusters


def build_graph_bundle(vault: Path, cfg: dict[str, Any], out_dir: Path, mode: str) -> Path:
    """
    Write graph-data.json + static D3 assets to out_dir.
    mode: \"links\" — force layout by connectivity only; \"knowledge\" — color by connected
    component (link cluster).
    """
    if mode not in (LINKS, KNOWLEDGE):
        raise ValueError(mode)
    raw = collect_wiki(vault, cfg)
    nodes_full = raw.get(NODES) or []

    tag_raw_nodes, tag_edges = _collect_tag_edges(vault, cfg)
    existing_ids = {n["id"] for n in nodes_full}
    nodes_full = nodes_full + [n for n in tag_raw_nodes if n["id"] not in existing_ids]

    all_wiki_edges = (raw.get(EDGES) or []) + tag_edges
    edges = _valid_edges(nodes_full, all_wiki_edges)

    id_to_title = {n["id"]: str(n.get(TITLE) or n["id"]) for n in nodes_full}
    slim: list[dict[str, Any]] = [
        {"id": n["id"], "path": n[PATH], "title": id_to_title[n["id"]]} for n in nodes_full
    ]
    node_ids = {n["id"] for n in slim}
    deg = _undirected_degrees(node_ids, edges)
    pairs = [(e[SOURCE], e[TARGET]) for e in edges]

    clusters = _assign_clusters(slim, mode, pairs, deg, id_to_title)

    pname = str((cfg.get(PERSONA) or {}).get(NAME) or DEFAULT_PERSONA_NAME)
    payload: dict[str, Any] = {
        "meta": {
            "mode": mode,
            "persona_name": pname,
            "title": "Wiki link graph"
            if mode == LINKS
            else "Knowledge clusters (linked components)",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "vault_path": str(vault.resolve()),
            "node_count": len(slim),
            "edge_count": len(edges),
        },
        "nodes": slim,
        "edges": edges,
        "clusters": clusters,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "graph-data.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding=UTF8
    )

    tpl = plugin_root() / TEMPLATES_DIR / "graph-bundle"
    if not tpl.is_dir():
        raise FileNotFoundError(f"Missing graph template: {tpl}")
    for f in tpl.iterdir():
        if f.suffix.lower() in (".html", ".js", ".css", ".svg", ".png") and f.is_file():
            shutil.copy2(f, out_dir / f.name)
    return out_dir

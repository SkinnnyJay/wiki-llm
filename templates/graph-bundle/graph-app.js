/* global d3 */

import { DETAIL_ID, KNOWLEDGE_MODE } from "./constants.js";
import { createTooltip, renderLegend, showDetail } from "./graph-panels.js";
import { renderGraph } from "./graph-render.js";

function linkNodes(nodeById, edges) {
  return edges
    .map((e) => {
      const s = nodeById[e.source],
        t = nodeById[e.target];
      return s && t ? { source: s, target: t } : null;
    })
    .filter(Boolean);
}

function colorScale(data, mode, nodes) {
  const palette = d3.schemeTableau10;
  const clusterCount = Math.max(1, (data.clusters || []).length || 1);

  return (d) => {
    if (mode === KNOWLEDGE_MODE && clusterCount > 1)
      return palette[d.cluster % palette.length];
    const t = d3
      .scaleSequential(d3.interpolateBlues)
      .domain([0, d3.max(nodes, (x) => x.degree) || 1]);
    return t(d.degree || 0);
  };
}

function setTitles(meta) {
  const pname = meta.persona_name || "Gennie";
  document.title = `${pname} · graph`;
  document.getElementById("graph-title").textContent =
    `${pname} — ${meta.title || "Wiki graph"}`;
  document.getElementById("persona-name").textContent = pname;
}

function mount(data, meta, mode, nodes) {
  document.getElementById("graph-meta").textContent =
    (meta.node_count || 0) +
    " pages · " +
    (meta.edge_count || 0) +
    " links · " +
    mode;

  const nodeById = {};
  nodes.forEach((n) => {
    nodeById[n.id] = n;
  });
  const links = linkNodes(nodeById, data.edges || []);

  if (mode === KNOWLEDGE_MODE && (data.clusters || []).length > 1) {
    renderLegend(data.clusters, d3.schemeTableau10);
  }

  const node = renderGraph({
    nodes,
    links,
    nodeColor: colorScale(data, mode, nodes),
  });
  const tooltip = createTooltip(mode);
  node
    .on("click", (_ev, d) => {
      showDetail(d, { edges: data.edges || [], nodeById, mode });
    })
    .on("mousemove", (ev, d) => {
      tooltip.show(ev, d);
    })
    .on("mouseleave", tooltip.hide);
}

async function main() {
  const res = await fetch("graph-data.json");
  if (!res.ok) {
    document.getElementById(DETAIL_ID).textContent =
      "Missing graph-data.json — run llm-wiki graph";
    return;
  }
  const data = await res.json();
  const meta = data.meta || {};
  const mode = meta.mode || "links";
  setTitles(meta);

  const nodes = (data.nodes || []).map((n) => Object.assign({}, n));
  if (!nodes.length) {
    document.getElementById("graph-sub").textContent = "No wiki pages found.";
    document.getElementById(DETAIL_ID).textContent =
      "Add markdown pages, then re-run llm-wiki graph.";
    return;
  }

  mount(data, meta, mode, nodes);
}

main();

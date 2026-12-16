/* global d3 */
import { CLASS_ATTR } from "./constants.js";

const MIN_ZOOM = 0.15;
const MAX_ZOOM = 5;
const FALLBACK_WIDTH_PX = 800;
const FALLBACK_HEIGHT_PX = 600;
const LINK_BASE_DISTANCE = 55;
const LINK_LEAF_SPREAD = 8;
const CHARGE_STRENGTH = -140;
const COLLISION_RADIUS = 22;
const REHEAT_ALPHA = 0.35;
const NODE_BASE_RADIUS = 6;
const NODE_MAX_GROWTH = 10;
const RADIUS_PER_LINK = 0.8;
const LABEL_OFFSET_X = 12;
const LABEL_OFFSET_Y = 4;
const LABEL_MAX_CHARS = 20;

function paneSize(pane) {
  return [
    pane.clientWidth || FALLBACK_WIDTH_PX,
    pane.clientHeight || FALLBACK_HEIGHT_PX,
  ];
}

function createSimulation(nodes, links, [width, height]) {
  return d3
    .forceSimulation(nodes)
    .force(
      "link",
      d3
        .forceLink(links)
        .id((d) => d.id)
        .distance(
          (l) =>
            LINK_BASE_DISTANCE +
            LINK_LEAF_SPREAD /
              (1 + Math.min(l.source.degree || 0, l.target.degree || 0)),
        ),
    )
    .force("charge", d3.forceManyBody().strength(CHARGE_STRENGTH))
    .force("center", d3.forceCenter(width / 2, height / 2))
    .force("collision", d3.forceCollide().radius(COLLISION_RADIUS));
}

function dragBehavior(sim) {
  return d3
    .drag()
    .on("start", (ev, d) => {
      if (!ev.active) sim.alphaTarget(REHEAT_ALPHA).restart();
      d.fx = d.x;
      d.fy = d.y;
    })
    .on("drag", (ev, d) => {
      d.fx = ev.x;
      d.fy = ev.y;
    })
    .on("end", (ev, d) => {
      if (!ev.active) sim.alphaTarget(0);
      d.fx = null;
      d.fy = null;
    });
}

function appendNodes(g, nodes, sim, nodeColor) {
  const node = g
    .append("g")
    .selectAll("g")
    .data(nodes)
    .join("g")
    .call(dragBehavior(sim));

  node
    .append("circle")
    .attr(CLASS_ATTR, "node-circle")
    .attr(
      "r",
      (d) =>
        NODE_BASE_RADIUS +
        Math.min(NODE_MAX_GROWTH, (d.degree || 0) * RADIUS_PER_LINK),
    )
    .attr("fill", nodeColor);

  node
    .append("text")
    .attr(CLASS_ATTR, "node-label")
    .attr("dx", LABEL_OFFSET_X)
    .attr("dy", LABEL_OFFSET_Y)
    .text(
      (d) =>
        (d.title || d.id).slice(0, LABEL_MAX_CHARS) +
        ((d.title || d.id).length > LABEL_MAX_CHARS ? "…" : ""),
    );
  return node;
}

export function renderGraph({ nodes, links, nodeColor }) {
  const wrap = document.querySelector(".graph-pane");
  const svg = d3.select("#graph-svg");
  const sim = createSimulation(nodes, links, paneSize(wrap));

  function resize() {
    const [width, height] = paneSize(wrap);
    svg.attr("viewBox", [0, 0, width, height]);
    sim.force("center", d3.forceCenter(width / 2, height / 2));
    sim.alpha(REHEAT_ALPHA).restart();
  }
  resize();
  window.addEventListener("resize", resize);

  const g = svg.append("g");

  const link = g
    .append("g")
    .selectAll("line")
    .data(links)
    .join("line")
    .attr(CLASS_ATTR, "link-line");

  const node = appendNodes(g, nodes, sim, nodeColor);

  sim.on("tick", () => {
    link
      .attr("x1", (l) => l.source.x)
      .attr("y1", (l) => l.source.y)
      .attr("x2", (l) => l.target.x)
      .attr("y2", (l) => l.target.y);
    node.attr("transform", (d) => `translate(${d.x},${d.y})`);
  });

  svg.call(
    d3
      .zoom()
      .scaleExtent([MIN_ZOOM, MAX_ZOOM])
      .on("zoom", (ev) => {
        g.attr("transform", ev.transform);
      }),
  );
  return node;
}

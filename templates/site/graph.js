/* global d3 */

import { CLASS_ATTR, CLICK_EVENT, DIMMED_CLASS } from "./constants.js";
import {
  createSimulation,
  dragBehavior,
  nodeR,
  paneSize,
  REHEAT_ALPHA,
} from "./simulation.js";

const LABEL_GAP = 4;
const LABEL_OFFSET_Y = 3;
const LABEL_MAX_CHARS = 22;
const LABEL_TRUNCATED_CHARS = 20;
const MIN_ZOOM = 0.15;
const MAX_ZOOM = 5;

function appendNodes(gRoot, model, sim) {
  const nodeSel = gRoot
    .append("g")
    .selectAll("g")
    .data(model.nodes)
    .join("g")
    .call(dragBehavior(sim));

  const circles = nodeSel
    .append("circle")
    .attr(CLASS_ATTR, "node-circle")
    .attr("r", nodeR)
    .attr("fill", model.colorOf);
  const lbls = nodeSel
    .append("text")
    .attr(CLASS_ATTR, "node-label")
    .attr("dx", (d) => nodeR(d) + LABEL_GAP)
    .attr("dy", LABEL_OFFSET_Y)
    .text((d) =>
      d.title.length > LABEL_MAX_CHARS
        ? `${d.title.slice(0, LABEL_TRUNCATED_CHARS)}…`
        : d.title,
    );
  return { nodeSel, circles, lbls };
}

function bindViewport(svg, gRoot, sim, pane) {
  svg.call(
    d3
      .zoom()
      .scaleExtent([MIN_ZOOM, MAX_ZOOM])
      .on("zoom", (ev) => {
        gRoot.attr("transform", ev.transform);
      }),
  );

  window.addEventListener("resize", () => {
    const [width, height] = paneSize(pane);
    svg.attr("viewBox", [0, 0, width, height]);
    sim.force("center", d3.forceCenter(width / 2, height / 2));
    sim.alpha(REHEAT_ALPHA).restart();
  });
}

function highlighter(neighborIds, { circles, lbls, linkSel }) {
  function highlightNeighbors(d) {
    const nbs = neighborIds[d.id];
    circles.classed(DIMMED_CLASS, (n) => n.id !== d.id && !nbs.has(n.id));
    lbls.classed(DIMMED_CLASS, (n) => n.id !== d.id && !nbs.has(n.id));
    linkSel.classed(
      DIMMED_CLASS,
      (l) => l.source.id !== d.id && l.target.id !== d.id,
    );
    linkSel.classed(
      "highlighted",
      (l) => l.source.id === d.id || l.target.id === d.id,
    );
    circles.filter((n) => n.id === d.id).classed("hovered", true);
  }

  function clearHighlight() {
    circles.classed(DIMMED_CLASS, false).classed("hovered", false);
    lbls.classed(DIMMED_CLASS, false);
    linkSel.classed(DIMMED_CLASS, false).classed("highlighted", false);
  }
  return { highlightNeighbors, clearHighlight };
}

export function createGraph(model, onSelect) {
  const pane = document.getElementById("graph-pane");
  const svg = d3.select("#graph-svg");
  const size = paneSize(pane);
  svg.attr("viewBox", [0, 0, ...size]);

  const gRoot = svg.append("g");
  const sim = createSimulation(model.nodes, model.simLinks, size);

  const linkSel = gRoot
    .append("g")
    .selectAll("line")
    .data(model.simLinks)
    .join("line")
    .attr(CLASS_ATTR, "edge-line");

  const { nodeSel, circles, lbls } = appendNodes(gRoot, model, sim);
  const selections = { circles, lbls, linkSel };
  const { highlightNeighbors, clearHighlight } = highlighter(
    model.neighborIds,
    selections,
  );
  nodeSel
    .on(CLICK_EVENT, (_ev, d) => {
      onSelect(d);
    })
    .on("mouseenter", (_ev, d) => {
      highlightNeighbors(d);
    })
    .on("mouseleave", clearHighlight);

  sim.on("tick", () => {
    linkSel
      .attr("x1", (l) => l.source.x)
      .attr("y1", (l) => l.source.y)
      .attr("x2", (l) => l.target.x)
      .attr("y2", (l) => l.target.y);
    nodeSel.attr("transform", (d) => `translate(${d.x},${d.y})`);
  });

  bindViewport(svg, gRoot, sim, pane);
  return selections;
}

/* global d3 */
const FALLBACK_WIDTH_PX = 800;
const FALLBACK_HEIGHT_PX = 600;
const LINK_DISTANCE = 55;
const CHARGE_STRENGTH = -100;
const COLLISION_PADDING = 3;
const NODE_BASE_RADIUS = 5;
const NODE_MAX_GROWTH = 11;
const RADIUS_PER_LINK = 0.8;
export const REHEAT_ALPHA = 0.3;

export function nodeR(d) {
  return (
    NODE_BASE_RADIUS +
    Math.min(NODE_MAX_GROWTH, (d.degree || 0) * RADIUS_PER_LINK)
  );
}

export function paneSize(pane) {
  return [
    pane.clientWidth || FALLBACK_WIDTH_PX,
    pane.clientHeight || FALLBACK_HEIGHT_PX,
  ];
}

export function createSimulation(nodes, simLinks, [width, height]) {
  return d3
    .forceSimulation(nodes)
    .force(
      "link",
      d3
        .forceLink(simLinks)
        .id((d) => d.id)
        .distance(LINK_DISTANCE),
    )
    .force("charge", d3.forceManyBody().strength(CHARGE_STRENGTH))
    .force("center", d3.forceCenter(width / 2, height / 2))
    .force(
      "collision",
      d3.forceCollide().radius((d) => nodeR(d) + COLLISION_PADDING),
    );
}

export function dragBehavior(sim) {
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

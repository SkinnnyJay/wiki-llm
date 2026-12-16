const PALETTE = [
  "#38bdf8",
  "#a78bfa",
  "#7dd3fc",
  "#c4b5fd",
  "#22d3ee",
  "#818cf8",
  "#67e8f9",
  "#ddd6fe",
  "#38bdf8",
];

export function dirOf(path) {
  const i = path.lastIndexOf("/");
  return i > 0 ? path.slice(0, i) : "";
}

function makeColorOf(nodes) {
  const dirs = Array.from(new Set(nodes.map((n) => dirOf(n.path)))).sort();
  const dirColor = {};
  dirs.forEach((d, i) => {
    dirColor[d] = PALETTE[i % PALETTE.length];
  });
  return (n) => dirColor[dirOf(n.path)] || PALETTE[0];
}

function linkNodes(nodes, rawEdges, nodeById) {
  const simLinks = rawEdges
    .map((e) => {
      const s = nodeById[e.source],
        t = nodeById[e.target];
      return s && t ? { source: s, target: t } : null;
    })
    .filter(Boolean);

  nodes.forEach((n) => {
    n.degree = 0;
  });
  simLinks.forEach((l) => {
    l.source.degree++;
    l.target.degree++;
  });
  return simLinks;
}

function neighborsOf(nodes, simLinks) {
  const neighborIds = {};
  nodes.forEach((n) => {
    neighborIds[n.id] = new Set();
  });
  simLinks.forEach((l) => {
    neighborIds[l.source.id].add(l.target.id);
    neighborIds[l.target.id].add(l.source.id);
  });
  return neighborIds;
}

export function buildModel(nodes, rawEdges) {
  const nodeById = {};
  nodes.forEach((n) => {
    nodeById[n.id] = n;
  });
  const simLinks = linkNodes(nodes, rawEdges, nodeById);
  return {
    nodes,
    nodeById,
    rawEdges,
    simLinks,
    neighborIds: neighborsOf(nodes, simLinks),
    colorOf: makeColorOf(nodes),
  };
}

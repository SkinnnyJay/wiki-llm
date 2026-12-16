import { el } from "./graph-dom.js";

const SAMPLE_TITLE_MAX_CHARS = 42;
const TOOLTIP_OFFSET_PX = 12;

function legendItem(c, color) {
  const dot = el("span", {
    cls: "legend-dot",
    style: `background:${color}`,
  });
  const label = el("span", { cls: "legend-label" });
  label.appendChild(el("strong", { text: `#${c.id}` }));
  label.appendChild(document.createTextNode(` · ${c.size} pages`));
  if (c.sample_title) {
    label.appendChild(el("br"));
    label.appendChild(
      el("span", {
        text: c.sample_title.slice(0, SAMPLE_TITLE_MAX_CHARS),
        style: "opacity:0.8",
      }),
    );
  }
  return el("div", { cls: "legend-item" }, [dot, label]);
}

export function renderLegend(clusters, palette) {
  const legend = document.getElementById("legend");
  const legendItems = document.getElementById("legend-items");
  legend.classList.remove("hidden");
  clusters.forEach((c) => {
    legendItems.appendChild(legendItem(c, palette[c.id % palette.length]));
  });
}

export function createTooltip(mode) {
  const tooltip = document.getElementById("tooltip");

  function show(ev, d) {
    tooltip.classList.remove("hidden");
    tooltip.style.left = `${ev.clientX + TOOLTIP_OFFSET_PX}px`;
    tooltip.style.top = `${ev.clientY + TOOLTIP_OFFSET_PX}px`;
    const cl = mode === "knowledge" ? `cluster ${d.cluster}` : "links view";
    tooltip.textContent = "";
    tooltip.appendChild(el("strong", { text: d.title }));
    tooltip.appendChild(el("br"));
    tooltip.appendChild(el("span", { cls: "tp-muted", text: d.path }));
    tooltip.appendChild(el("br"));
    tooltip.appendChild(document.createTextNode(`degree ${d.degree} · ${cl}`));
  }

  function hide() {
    tooltip.classList.add("hidden");
  }
  return { show, hide };
}

function neighborTitles(edges, nodeById, id) {
  return edges
    .filter((e) => e.source === id || e.target === id)
    .map((e) => {
      const o = e.source === id ? e.target : e.source;
      const n = nodeById[o];
      return n ? n.title : o;
    });
}

export function showDetail(d, { edges, nodeById, mode }) {
  const detailEl = document.getElementById("detail");
  detailEl.textContent = "";
  detailEl.appendChild(el("div", { cls: "detail-node-title", text: d.title }));
  detailEl.appendChild(el("div", { cls: "detail-node-path", text: d.path }));

  const nb = neighborTitles(edges, nodeById, d.id);

  let metaText = `Degree: ${d.degree}`;
  if (mode === "knowledge") metaText += ` · Cluster: ${d.cluster}`;
  detailEl.appendChild(el("div", { cls: "detail-node-meta", text: metaText }));

  detailEl.appendChild(
    el("div", { cls: "detail-links-label", text: `Linked to (${nb.length})` }),
  );
  const list = el("ul", { cls: "detail-link-list" });
  if (nb.length) {
    nb.forEach((t) => {
      list.appendChild(el("li", { text: t }));
    });
  } else {
    list.appendChild(el("li", { text: "—" }));
  }
  detailEl.appendChild(list);
}

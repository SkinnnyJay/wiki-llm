/* global d3 */
(async () => {
  const MIN_ZOOM = 0.15;
  const MAX_ZOOM = 5;
  const SAMPLE_TITLE_MAX_CHARS = 42;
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
  const TOOLTIP_OFFSET_PX = 12;

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs)
      Object.keys(attrs).forEach((k) => {
        if (k === "text") node.textContent = attrs[k];
        else if (k === "cls") node.className = attrs[k];
        else if (k === "style") node.setAttribute("style", attrs[k]);
        else node.setAttribute(k, attrs[k]);
      });
    if (children)
      children.forEach((c) => {
        if (c) node.appendChild(c);
      });
    return node;
  }

  const res = await fetch("graph-data.json");
  if (!res.ok) {
    document.getElementById("detail").textContent =
      "Missing graph-data.json — run llm-wiki graph";
    return;
  }
  const data = await res.json();
  const meta = data.meta || {};
  const mode = meta.mode || "links";
  const pname = meta.persona_name || "Gennie";

  document.title = `${pname} · graph`;
  document.getElementById("graph-title").textContent =
    `${pname} — ${meta.title || "Wiki graph"}`;
  document.getElementById("persona-name").textContent = pname;

  const nodes = (data.nodes || []).map((n) => Object.assign({}, n));
  if (!nodes.length) {
    document.getElementById("graph-sub").textContent = "No wiki pages found.";
    document.getElementById("detail").textContent =
      "Add markdown pages, then re-run llm-wiki graph.";
    return;
  }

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
  const links = (data.edges || [])
    .map((e) => {
      const s = nodeById[e.source],
        t = nodeById[e.target];
      return s && t ? { source: s, target: t } : null;
    })
    .filter(Boolean);

  const palette = d3.schemeTableau10;
  const clusterCount = Math.max(1, (data.clusters || []).length || 1);

  function nodeColor(d) {
    if (mode === "knowledge" && clusterCount > 1)
      return palette[d.cluster % palette.length];
    const t = d3
      .scaleSequential(d3.interpolateBlues)
      .domain([0, d3.max(nodes, (x) => x.degree) || 1]);
    return t(d.degree || 0);
  }

  const legend = document.getElementById("legend");
  const legendItems = document.getElementById("legend-items");
  if (mode === "knowledge" && (data.clusters || []).length > 1) {
    legend.classList.remove("hidden");
    data.clusters.forEach((c) => {
      const color = palette[c.id % palette.length];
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
      legendItems.appendChild(el("div", { cls: "legend-item" }, [dot, label]));
    });
  }

  const wrap = document.querySelector(".graph-pane");
  const svg = d3.select("#graph-svg");
  function w() {
    return wrap.clientWidth || FALLBACK_WIDTH_PX;
  }
  function h() {
    return wrap.clientHeight || FALLBACK_HEIGHT_PX;
  }

  const sim = d3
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
    .force("center", d3.forceCenter(w() / 2, h() / 2))
    .force("collision", d3.forceCollide().radius(COLLISION_RADIUS));

  function resize() {
    svg.attr("viewBox", [0, 0, w(), h()]);
    sim.force("center", d3.forceCenter(w() / 2, h() / 2));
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
    .attr("class", "link-line");

  const node = g
    .append("g")
    .selectAll("g")
    .data(nodes)
    .join("g")
    .call(
      d3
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
        }),
    )
    .on("click", (_ev, d) => {
      showDetail(d);
    })
    .on("mousemove", (ev, d) => {
      showTooltip(ev, d);
    })
    .on("mouseleave", hideTooltip);

  node
    .append("circle")
    .attr("class", "node-circle")
    .attr(
      "r",
      (d) =>
        NODE_BASE_RADIUS +
        Math.min(NODE_MAX_GROWTH, (d.degree || 0) * RADIUS_PER_LINK),
    )
    .attr("fill", nodeColor);

  node
    .append("text")
    .attr("class", "node-label")
    .attr("dx", LABEL_OFFSET_X)
    .attr("dy", LABEL_OFFSET_Y)
    .text(
      (d) =>
        (d.title || d.id).slice(0, LABEL_MAX_CHARS) +
        ((d.title || d.id).length > LABEL_MAX_CHARS ? "…" : ""),
    );

  const tooltip = document.getElementById("tooltip");

  function showTooltip(ev, d) {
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

  function hideTooltip() {
    tooltip.classList.add("hidden");
  }

  function showDetail(d) {
    const detailEl = document.getElementById("detail");
    detailEl.textContent = "";
    detailEl.appendChild(
      el("div", { cls: "detail-node-title", text: d.title }),
    );
    detailEl.appendChild(el("div", { cls: "detail-node-path", text: d.path }));

    const nb = (data.edges || [])
      .filter((e) => e.source === d.id || e.target === d.id)
      .map((e) => {
        const o = e.source === d.id ? e.target : e.source;
        const n = nodeById[o];
        return n ? n.title : o;
      });

    let metaText = `Degree: ${d.degree}`;
    if (mode === "knowledge") metaText += ` · Cluster: ${d.cluster}`;
    detailEl.appendChild(
      el("div", { cls: "detail-node-meta", text: metaText }),
    );

    detailEl.appendChild(
      el("div", {
        cls: "detail-links-label",
        text: `Linked to (${nb.length})`,
      }),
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
})();

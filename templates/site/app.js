/* global d3, marked, DOMPurify */
(async () => {
  const DOT_PX = { xs: 7, s: 8, m: 9, l: 10, xl: 11, xxl: 12 };
  const LEDGER_DOT_SIZES_PX = [
    DOT_PX.xxl,
    DOT_PX.s,
    DOT_PX.l,
    DOT_PX.xs,
    DOT_PX.xl,
    DOT_PX.m,
    DOT_PX.s,
    DOT_PX.l,
    DOT_PX.xs,
    DOT_PX.xxl,
  ];
  const FALLBACK_WIDTH_PX = 800;
  const FALLBACK_HEIGHT_PX = 600;
  const LINK_DISTANCE = 55;
  const CHARGE_STRENGTH = -100;
  const COLLISION_PADDING = 3;
  const NODE_BASE_RADIUS = 5;
  const NODE_MAX_GROWTH = 11;
  const RADIUS_PER_LINK = 0.8;
  const REHEAT_ALPHA = 0.3;
  const LABEL_GAP = 4;
  const LABEL_OFFSET_Y = 3;
  const LABEL_MAX_CHARS = 22;
  const LABEL_TRUNCATED_CHARS = 20;
  const MIN_ZOOM = 0.15;
  const MAX_ZOOM = 5;
  const FRONTMATTER_FENCE = "---";

  function applyAttr(node, key, value) {
    if (key === "text") node.textContent = value;
    else if (key === "cls") node.className = value;
    else if (key === "style") node.setAttribute("style", value);
    else if (key === "onclick") node.addEventListener("click", value);
    else node.setAttribute(key, value);
  }

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs)
      Object.keys(attrs).forEach((k) => {
        applyAttr(node, k, attrs[k]);
      });
    if (children)
      children.forEach((c) => {
        if (c) node.appendChild(c);
      });
    return node;
  }

  function svgEl(tag, attrs) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    if (attrs)
      Object.keys(attrs).forEach((k) => {
        node.setAttribute(k, attrs[k]);
      });
    return node;
  }

  const res = await fetch("wiki-data.json");
  if (!res.ok) {
    const emptyEl = document.getElementById("reader-empty");
    emptyEl.textContent = "";
    emptyEl.appendChild(
      el("p", {
        text: "Missing wiki-data.json — run: llm-wiki build-site",
        style: "color:var(--muted)",
      }),
    );
    return;
  }
  const data = await res.json();
  const meta = data.meta || {};
  const pname = meta.personaName || "Gennie";

  document.title = `${pname} · wiki`;
  document.getElementById("persona-name").textContent = pname;

  const nodes = (data.nodes || []).map((n) => Object.assign({}, n));
  if (!nodes.length) {
    document.getElementById("reader-empty").querySelector("p").textContent =
      "No wiki pages yet. Add markdown to wiki/ and rebuild.";
    return;
  }

  const nodeById = {};
  nodes.forEach((n) => {
    nodeById[n.id] = n;
  });

  const rawEdges = data.edges || [];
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

  function dirOf(path) {
    const i = path.lastIndexOf("/");
    return i > 0 ? path.slice(0, i) : "";
  }
  const dirs = Array.from(new Set(nodes.map((n) => dirOf(n.path)))).sort();
  const palette = [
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
  const dirColor = {};
  dirs.forEach((d, i) => {
    dirColor[d] = palette[i % palette.length];
  });
  function colorOf(n) {
    return dirColor[dirOf(n.path)] || palette[0];
  }

  const neighborIds = {};
  nodes.forEach((n) => {
    neighborIds[n.id] = new Set();
  });
  simLinks.forEach((l) => {
    neighborIds[l.source.id].add(l.target.id);
    neighborIds[l.target.id].add(l.source.id);
  });

  function absoluteWikiPath(relPath) {
    const root = meta.vaultAbsolutePath || "";
    return root ? `${root.replace(/\/$/, "")}/wiki/${relPath}` : "";
  }

  function openFileHref(absPath) {
    if (!absPath) return "#";
    const scheme = meta.openFileScheme || "file";
    if (scheme === "vscode") return `vscode://file${absPath}`;
    if (scheme === "cursor") return `cursor://file${absPath}`;
    return `file://${absPath}`;
  }

  (function buildTree() {
    const treeEl = document.getElementById("file-tree");
    const groups = {};
    nodes.forEach((n) => {
      const dir = dirOf(n.path);
      if (!groups[dir]) groups[dir] = [];
      groups[dir].push(n);
    });

    Object.keys(groups)
      .sort((a, b) => (!a ? -1 : !b ? 1 : a.localeCompare(b)))
      .forEach((dir) => {
        const g = el("div", { cls: "tree-group" });

        if (dir) {
          const chevronSvg = svgEl("svg", {
            class: "tree-group-chevron",
            viewBox: "0 0 12 12",
            fill: "none",
            stroke: "currentColor",
            "stroke-width": "1.5",
            "stroke-linecap": "round",
          });
          chevronSvg.appendChild(svgEl("path", { d: "M4 2l4 4-4 4" }));

          const folderLabels = meta.folderLabels || {};
          const friendlyName =
            folderLabels[dir] ||
            dir
              .replace(/[-_]/g, " ")
              .replace(/\b\w/g, (c) => c.toUpperCase())
              .replace(/\bAi\s*Ml\b/gi, "AI/ML")
              .replace(/\bAi\b/g, "AI")
              .replace(/\bMl\b/g, "ML")
              .replace(/\bLlm\b/g, "LLM")
              .replace(/\bApi\b/g, "API")
              .replace(/\bNlp\b/g, "NLP");
          const folderSvg = svgEl("svg", {
            class: "tree-folder-icon",
            viewBox: "0 0 16 16",
            fill: "currentColor",
          });
          folderSvg.appendChild(
            svgEl("path", {
              d: "M1.5 2A1.5 1.5 0 0 0 0 3.5v9A1.5 1.5 0 0 0 1.5 14h13a1.5 1.5 0 0 0 1.5-1.5V5.5A1.5 1.5 0 0 0 14.5 4H7.414a1 1 0 0 1-.707-.293L5.854 2.854A2 2 0 0 0 4.44 2.1z",
            }),
          );
          const lbl = el(
            "button",
            {
              cls: "tree-group-label",
              type: "button",
              "aria-expanded": "true",
              onclick: () => {
                const collapsed = g.classList.toggle("collapsed");
                lbl.setAttribute("aria-expanded", String(!collapsed));
              },
            },
            [chevronSvg, folderSvg, el("span", { text: friendlyName })],
          );
          g.appendChild(lbl);
        }

        const items = el("div", { cls: "tree-group-items" });
        groups[dir]
          .sort((a, b) => a.title.localeCompare(b.title))
          .forEach((n) => {
            const dot = el("span", {
              cls: "tree-dot",
              style: `background:${colorOf(n)}`,
            });
            const txt = el("span", { cls: "tree-item-text", text: n.title });
            const item = el(
              "button",
              {
                cls: "tree-item",
                type: "button",
                "data-id": n.id,
                onclick: () => {
                  selectNode(n);
                },
              },
              [dot, txt],
            );
            items.appendChild(item);
          });
        g.appendChild(items);
        treeEl.appendChild(g);
      });
  })();

  const graphPane = document.getElementById("graph-pane");
  const svg = d3.select("#graph-svg");
  function w() {
    return graphPane.clientWidth || FALLBACK_WIDTH_PX;
  }
  function h() {
    return graphPane.clientHeight || FALLBACK_HEIGHT_PX;
  }
  svg.attr("viewBox", [0, 0, w(), h()]);

  const gRoot = svg.append("g");

  const sim = d3
    .forceSimulation(nodes)
    .force(
      "link",
      d3
        .forceLink(simLinks)
        .id((d) => d.id)
        .distance(LINK_DISTANCE),
    )
    .force("charge", d3.forceManyBody().strength(CHARGE_STRENGTH))
    .force("center", d3.forceCenter(w() / 2, h() / 2))
    .force(
      "collision",
      d3.forceCollide().radius((d) => nodeR(d) + COLLISION_PADDING),
    );

  function nodeR(d) {
    return (
      NODE_BASE_RADIUS +
      Math.min(NODE_MAX_GROWTH, (d.degree || 0) * RADIUS_PER_LINK)
    );
  }

  const linkSel = gRoot
    .append("g")
    .selectAll("line")
    .data(simLinks)
    .join("line")
    .attr("class", "edge-line");

  const nodeSel = gRoot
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
      selectNode(d);
    })
    .on("mouseenter", (_ev, d) => {
      highlightNeighbors(d);
    })
    .on("mouseleave", clearHighlight);

  const circles = nodeSel
    .append("circle")
    .attr("class", "node-circle")
    .attr("r", nodeR)
    .attr("fill", colorOf);
  const lbls = nodeSel
    .append("text")
    .attr("class", "node-label")
    .attr("dx", (d) => nodeR(d) + LABEL_GAP)
    .attr("dy", LABEL_OFFSET_Y)
    .text((d) =>
      d.title.length > LABEL_MAX_CHARS
        ? `${d.title.slice(0, LABEL_TRUNCATED_CHARS)}…`
        : d.title,
    );

  sim.on("tick", () => {
    linkSel
      .attr("x1", (l) => l.source.x)
      .attr("y1", (l) => l.source.y)
      .attr("x2", (l) => l.target.x)
      .attr("y2", (l) => l.target.y);
    nodeSel.attr("transform", (d) => `translate(${d.x},${d.y})`);
  });

  svg.call(
    d3
      .zoom()
      .scaleExtent([MIN_ZOOM, MAX_ZOOM])
      .on("zoom", (ev) => {
        gRoot.attr("transform", ev.transform);
      }),
  );

  window.addEventListener("resize", () => {
    svg.attr("viewBox", [0, 0, w(), h()]);
    sim.force("center", d3.forceCenter(w() / 2, h() / 2));
    sim.alpha(REHEAT_ALPHA).restart();
  });

  document.getElementById("graph-stats").textContent =
    `${nodes.length} pages · ${simLinks.length} links`;

  function highlightNeighbors(d) {
    const nbs = neighborIds[d.id];
    circles.classed("dimmed", (n) => n.id !== d.id && !nbs.has(n.id));
    lbls.classed("dimmed", (n) => n.id !== d.id && !nbs.has(n.id));
    linkSel.classed(
      "dimmed",
      (l) => l.source.id !== d.id && l.target.id !== d.id,
    );
    linkSel.classed(
      "highlighted",
      (l) => l.source.id === d.id || l.target.id === d.id,
    );
    circles.filter((n) => n.id === d.id).classed("hovered", true);
  }

  function clearHighlight() {
    circles.classed("dimmed", false).classed("hovered", false);
    lbls.classed("dimmed", false);
    linkSel.classed("dimmed", false).classed("highlighted", false);
  }

  function selectNode(d) {
    document.querySelectorAll(".tree-item").forEach((item) => {
      item.classList.toggle("active", item.getAttribute("data-id") === d.id);
    });
    circles.classed("selected", (n) => n.id === d.id);
    showReader(d);
  }

  function showReader(d) {
    document.getElementById("reader-empty").style.display = "none";
    const scroll = document.getElementById("reader-scroll");
    scroll.style.display = "";

    const abs = absoluteWikiPath(d.path);
    const scheme = meta.openFileScheme || "file";
    const href = openFileHref(abs);

    const seen = {};
    const uniqueLinked = rawEdges
      .filter((e) => e.source === d.id || e.target === d.id)
      .map((e) => (e.source === d.id ? e.target : e.source))
      .filter((id) => {
        if (!nodeById[id] || seen[id]) return false;
        seen[id] = true;
        return true;
      })
      .map((id) => nodeById[id]);

    const hdr = document.getElementById("reader-header");
    hdr.textContent = "";
    hdr.appendChild(el("div", { cls: "reader-title", text: d.title }));

    const metaRow = el("div", { cls: "reader-meta" });
    const today = new Date().toISOString().slice(0, 10);
    metaRow.appendChild(el("span", { text: `Last updated: ${today}` }));
    metaRow.appendChild(el("span", { cls: "dot", text: "·" }));
    metaRow.appendChild(
      el("span", {
        text:
          uniqueLinked.length +
          " link" +
          (uniqueLinked.length !== 1 ? "s" : ""),
      }),
    );
    if (abs) {
      metaRow.appendChild(el("span", { cls: "dot", text: "·" }));
      metaRow.appendChild(
        el("a", {
          cls: "open-file-link",
          href: href,
          text: `Open in ${scheme}`,
        }),
      );
    }
    hdr.appendChild(metaRow);

    /* Markdown body — only place we use sanitized HTML rendering */
    let md = d.markdown || "";
    if (md.startsWith(FRONTMATTER_FENCE)) {
      const fmEnd = md.indexOf("\n---", FRONTMATTER_FENCE.length);
      if (fmEnd !== -1)
        md = md.slice(fmEnd + FRONTMATTER_FENCE.length + 1).trimStart();
    }
    md = md.replace(/^#\s+.+\n+/, "");
    const dirty = marked.parse(md);
    const bodyEl = document.getElementById("reader-body");
    const safeContainer = document.createElement("div");
    safeContainer.appendChild(
      DOMPurify.sanitize(dirty, { RETURN_DOM_FRAGMENT: true }),
    );
    bodyEl.textContent = "";
    bodyEl.appendChild(safeContainer);

    const section = document.getElementById("linked-section");
    section.textContent = "";
    if (uniqueLinked.length) {
      section.appendChild(
        el("div", { cls: "linked-heading", text: "Linked pages" }),
      );
      const cards = el("div", { cls: "linked-cards" });
      uniqueLinked.forEach((n) => {
        const c = colorOf(n);
        const colorBar = el("div", {
          cls: "linked-card-color",
          style:
            "background:linear-gradient(135deg, " +
            c +
            "22 0%, #0f162988 40%, " +
            c +
            "33 100%), radial-gradient(circle at 30% 60%, " +
            c +
            "44, transparent 60%), var(--bg-surface)",
        });
        const title = el("div", { cls: "linked-card-title", text: n.title });
        const path = el("div", { cls: "linked-card-path", text: n.path });
        const card = el(
          "div",
          {
            cls: "linked-card",
            "data-id": n.id,
            onclick: () => {
              selectNode(n);
            },
          },
          [colorBar, title, path],
        );
        cards.appendChild(card);
      });
      section.appendChild(cards);
    }
    scroll.scrollTop = 0;
  }

  (function renderLedger() {
    const ledgerEl = document.getElementById("app-ledger");
    const entries = data.ledger || [];
    if (!entries.length) {
      ledgerEl.classList.add("empty");
      return;
    }
    entries.forEach((c, i) => {
      const sz = LEDGER_DOT_SIZES_PX[i % LEDGER_DOT_SIZES_PX.length];
      const dot = el("span", {
        cls: "ledger-dot",
        style: `width:${sz}px;height:${sz}px`,
      });
      const subject = String(c.subject || "");
      let tag = null;
      let title = subject;
      const m = subject.match(/^\[([^\]]+)\]\s*(.*)$/);
      if (m) {
        tag = m[1];
        title = (m[2] || "").trim() || tag;
      }
      const meta = el("div", { cls: "ledger-meta" });
      meta.appendChild(
        el("time", { cls: "ledger-date", datetime: c.date, text: c.date }),
      );
      if (tag) meta.appendChild(el("span", { cls: "ledger-tag", text: tag }));
      const subj = el("p", { cls: "ledger-subject", text: title });
      subj.setAttribute("title", subject);
      const body = el("div", { cls: "ledger-body" }, [meta, subj]);
      ledgerEl.appendChild(el("div", { cls: "ledger-entry" }, [dot, body]));
    });
  })();

  (function initSearch() {
    const input = document.getElementById("search-input");
    document.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        input.focus();
        input.select();
      }
      if (e.key === "Escape" && document.activeElement === input) {
        input.value = "";
        applyFilter("");
        input.blur();
      }
    });
    input.addEventListener("input", () => {
      applyFilter(input.value);
    });

    function applyFilter(q) {
      const lower = q.toLowerCase().trim();
      const matches = new Set();
      if (lower) {
        nodes.forEach((n) => {
          if (
            n.title.toLowerCase().indexOf(lower) !== -1 ||
            n.path.toLowerCase().indexOf(lower) !== -1
          )
            matches.add(n.id);
        });
      }
      document.querySelectorAll(".tree-item").forEach((item) => {
        item.style.display =
          !lower || matches.has(item.getAttribute("data-id")) ? "" : "none";
      });
      if (lower) {
        circles.classed("dimmed", (n) => !matches.has(n.id));
        lbls.classed("dimmed", (n) => !matches.has(n.id));
        linkSel.classed(
          "dimmed",
          (l) => !matches.has(l.source.id) && !matches.has(l.target.id),
        );
      } else {
        circles.classed("dimmed", false);
        lbls.classed("dimmed", false);
        linkSel.classed("dimmed", false);
      }
    }
  })();

  document
    .getElementById("toggle-sidebar")
    .addEventListener("click", function () {
      const sidebar = document.getElementById("sidebar");
      const collapsed = sidebar.classList.toggle("collapsed");
      this.setAttribute("aria-expanded", String(!collapsed));
    });
})();

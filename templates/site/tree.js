import { BUTTON_TAG, DISPLAY_NONE, SPAN_TAG } from "./constants.js";
import { el, svgEl } from "./dom.js";
import { dirOf } from "./model.js";

const FOLDER_PATH =
  "M1.5 2A1.5 1.5 0 0 0 0 3.5v9A1.5 1.5 0 0 0 1.5 14h13a1.5 1.5 0 0 0 1.5-1.5V5.5A1.5 1.5 0 0 0 14.5 4H7.414a1 1 0 0 1-.707-.293L5.854 2.854A2 2 0 0 0 4.44 2.1z";

function friendlyName(dir, folderLabels) {
  return (
    folderLabels[dir] ||
    dir
      .replace(/[-_]/g, " ")
      .replace(/\b\w/g, (c) => c.toUpperCase())
      .replace(/\bAi\s*Ml\b/gi, "AI/ML")
      .replace(/\bAi\b/g, "AI")
      .replace(/\bMl\b/g, "ML")
      .replace(/\bLlm\b/g, "LLM")
      .replace(/\bApi\b/g, "API")
      .replace(/\bNlp\b/g, "NLP")
  );
}

function chevronIcon() {
  const chevronSvg = svgEl("svg", {
    class: "tree-group-chevron",
    viewBox: "0 0 12 12",
    fill: DISPLAY_NONE,
    stroke: "currentColor",
    "stroke-width": "1.5",
    "stroke-linecap": "round",
  });
  chevronSvg.appendChild(svgEl("path", { d: "M4 2l4 4-4 4" }));
  return chevronSvg;
}

function folderIcon() {
  const folderSvg = svgEl("svg", {
    class: "tree-folder-icon",
    viewBox: "0 0 16 16",
    fill: "currentColor",
  });
  folderSvg.appendChild(svgEl("path", { d: FOLDER_PATH }));
  return folderSvg;
}

function groupLabel(group, name) {
  const lbl = el(
    BUTTON_TAG,
    {
      cls: "tree-group-label",
      type: BUTTON_TAG,
      "aria-expanded": "true",
      onclick: () => {
        const collapsed = group.classList.toggle("collapsed");
        lbl.setAttribute("aria-expanded", String(!collapsed));
      },
    },
    [chevronIcon(), folderIcon(), el(SPAN_TAG, { text: name })],
  );
  return lbl;
}

function treeItem(n, colorOf, onSelect) {
  const dot = el(SPAN_TAG, {
    cls: "tree-dot",
    style: `background:${colorOf(n)}`,
  });
  const txt = el(SPAN_TAG, { cls: "tree-item-text", text: n.title });
  return el(
    BUTTON_TAG,
    {
      cls: "tree-item",
      type: BUTTON_TAG,
      "data-id": n.id,
      onclick: () => {
        onSelect(n);
      },
    },
    [dot, txt],
  );
}

function groupByDir(nodes) {
  const groups = {};
  nodes.forEach((n) => {
    const dir = dirOf(n.path);
    if (!groups[dir]) groups[dir] = [];
    groups[dir].push(n);
  });
  return groups;
}

export function buildTree(model, meta, onSelect) {
  const treeEl = document.getElementById("file-tree");
  const groups = groupByDir(model.nodes);

  Object.keys(groups)
    .sort((a, b) => (!a ? -1 : !b ? 1 : a.localeCompare(b)))
    .forEach((dir) => {
      const g = el("div", { cls: "tree-group" });

      if (dir) {
        const folderLabels = meta.folderLabels || {};
        g.appendChild(groupLabel(g, friendlyName(dir, folderLabels)));
      }

      const items = el("div", { cls: "tree-group-items" });
      groups[dir]
        .sort((a, b) => a.title.localeCompare(b.title))
        .forEach((n) => {
          items.appendChild(treeItem(n, model.colorOf, onSelect));
        });
      g.appendChild(items);
      treeEl.appendChild(g);
    });
}

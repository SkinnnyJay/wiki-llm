/* global marked, DOMPurify */

import { DISPLAY_NONE, READER_EMPTY_ID, SPAN_TAG } from "./constants.js";
import { el } from "./dom.js";

const FRONTMATTER_FENCE = "---";
const ISO_DATE_LENGTH = 10;

function absoluteWikiPath(meta, relPath) {
  const root = meta.vaultAbsolutePath || "";
  return root ? `${root.replace(/\/$/, "")}/wiki/${relPath}` : "";
}

function openFileHref(scheme, absPath) {
  if (!absPath) return "#";
  if (scheme === "vscode") return `vscode://file${absPath}`;
  if (scheme === "cursor") return `cursor://file${absPath}`;
  return `file://${absPath}`;
}

function linkedNodes({ rawEdges, nodeById }, d) {
  const seen = {};
  return rawEdges
    .filter((e) => e.source === d.id || e.target === d.id)
    .map((e) => (e.source === d.id ? e.target : e.source))
    .filter((id) => {
      if (!nodeById[id] || seen[id]) return false;
      seen[id] = true;
      return true;
    })
    .map((id) => nodeById[id]);
}

function renderHeader(meta, d, linkCount) {
  const abs = absoluteWikiPath(meta, d.path);
  const scheme = meta.openFileScheme || "file";
  const href = openFileHref(scheme, abs);

  const hdr = document.getElementById("reader-header");
  hdr.textContent = "";
  hdr.appendChild(el("div", { cls: "reader-title", text: d.title }));

  const metaRow = el("div", { cls: "reader-meta" });
  const today = new Date().toISOString().slice(0, ISO_DATE_LENGTH);
  metaRow.appendChild(el(SPAN_TAG, { text: `Last updated: ${today}` }));
  metaRow.appendChild(el(SPAN_TAG, { cls: "dot", text: "·" }));
  metaRow.appendChild(
    el(SPAN_TAG, { text: `${linkCount} link${linkCount !== 1 ? "s" : ""}` }),
  );
  if (abs) {
    metaRow.appendChild(el(SPAN_TAG, { cls: "dot", text: "·" }));
    metaRow.appendChild(
      el("a", {
        cls: "open-file-link",
        href: href,
        text: `Open in ${scheme}`,
      }),
    );
  }
  hdr.appendChild(metaRow);
}

function stripPreamble(markdown) {
  let md = markdown;
  if (md.startsWith(FRONTMATTER_FENCE)) {
    const fmEnd = md.indexOf("\n---", FRONTMATTER_FENCE.length);
    if (fmEnd !== -1)
      md = md.slice(fmEnd + FRONTMATTER_FENCE.length + 1).trimStart();
  }
  return md.replace(/^#\s+.+\n+/, "");
}

/* Markdown body — only place we use sanitized HTML rendering */
function renderBody(markdown) {
  const dirty = marked.parse(stripPreamble(markdown));
  const bodyEl = document.getElementById("reader-body");
  const safeContainer = document.createElement("div");
  safeContainer.appendChild(
    DOMPurify.sanitize(dirty, { RETURN_DOM_FRAGMENT: true }),
  );
  bodyEl.textContent = "";
  bodyEl.appendChild(safeContainer);
}

function linkedCard(n, color, onSelect) {
  const colorBar = el("div", {
    cls: "linked-card-color",
    style:
      "background:linear-gradient(135deg, " +
      color +
      "22 0%, #0f162988 40%, " +
      color +
      "33 100%), radial-gradient(circle at 30% 60%, " +
      color +
      "44, transparent 60%), var(--bg-surface)",
  });
  const title = el("div", { cls: "linked-card-title", text: n.title });
  const path = el("div", { cls: "linked-card-path", text: n.path });
  return el(
    "div",
    {
      cls: "linked-card",
      "data-id": n.id,
      onclick: () => {
        onSelect(n);
      },
    },
    [colorBar, title, path],
  );
}

function renderLinked(linked, colorOf, onSelect) {
  const section = document.getElementById("linked-section");
  section.textContent = "";
  if (!linked.length) return;
  section.appendChild(
    el("div", { cls: "linked-heading", text: "Linked pages" }),
  );
  const cards = el("div", { cls: "linked-cards" });
  linked.forEach((n) => {
    cards.appendChild(linkedCard(n, colorOf(n), onSelect));
  });
  section.appendChild(cards);
}

export function showReader(model, meta, d, onSelect) {
  document.getElementById(READER_EMPTY_ID).style.display = DISPLAY_NONE;
  const scroll = document.getElementById("reader-scroll");
  scroll.style.display = "";

  const linked = linkedNodes(model, d);
  renderHeader(meta, d, linked.length);
  renderBody(d.markdown || "");
  renderLinked(linked, model.colorOf, onSelect);
  scroll.scrollTop = 0;
}

import { CLICK_EVENT, READER_EMPTY_ID } from "./constants.js";
import { el } from "./dom.js";
import { createGraph } from "./graph.js";
import { renderLedger } from "./ledger.js";
import { buildModel } from "./model.js";
import { showReader } from "./reader.js";
import { initSearch } from "./search.js";
import { buildTree } from "./tree.js";

function showMissingData() {
  const emptyEl = document.getElementById(READER_EMPTY_ID);
  emptyEl.textContent = "";
  emptyEl.appendChild(
    el("p", {
      text: "Missing wiki-data.json — run: llm-wiki build-site",
      style: "color:var(--muted)",
    }),
  );
}

function initSidebarToggle() {
  document
    .getElementById("toggle-sidebar")
    .addEventListener(CLICK_EVENT, function () {
      const sidebar = document.getElementById("sidebar");
      const collapsed = sidebar.classList.toggle("collapsed");
      this.setAttribute("aria-expanded", String(!collapsed));
    });
}

function mount(model, meta, ledger) {
  let selections;
  function selectNode(d) {
    document.querySelectorAll(".tree-item").forEach((item) => {
      item.classList.toggle("active", item.getAttribute("data-id") === d.id);
    });
    selections.circles.classed("selected", (n) => n.id === d.id);
    showReader(model, meta, d, selectNode);
  }

  buildTree(model, meta, selectNode);
  selections = createGraph(model, selectNode);
  document.getElementById("graph-stats").textContent =
    `${model.nodes.length} pages · ${model.simLinks.length} links`;
  renderLedger(ledger);
  initSearch(model.nodes, selections);
  initSidebarToggle();
}

async function main() {
  const res = await fetch("wiki-data.json");
  if (!res.ok) {
    showMissingData();
    return;
  }
  const data = await res.json();
  const meta = data.meta || {};
  const pname = meta.personaName || "Gennie";

  document.title = `${pname} · wiki`;
  document.getElementById("persona-name").textContent = pname;

  const nodes = (data.nodes || []).map((n) => Object.assign({}, n));
  if (!nodes.length) {
    document.getElementById(READER_EMPTY_ID).querySelector("p").textContent =
      "No wiki pages yet. Add markdown to wiki/ and rebuild.";
    return;
  }

  mount(buildModel(nodes, data.edges || []), meta, data.ledger || []);
}

main();

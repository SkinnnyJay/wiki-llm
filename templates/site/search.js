function matchingIds(nodes, lower) {
  const matches = new Set();
  if (!lower) return matches;
  nodes.forEach((n) => {
    if (
      n.title.toLowerCase().indexOf(lower) !== -1 ||
      n.path.toLowerCase().indexOf(lower) !== -1
    )
      matches.add(n.id);
  });
  return matches;
}

function applyFilter(q, nodes, { circles, lbls, linkSel }) {
  const lower = q.toLowerCase().trim();
  const matches = matchingIds(nodes, lower);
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

export function initSearch(nodes, selections) {
  const input = document.getElementById("search-input");
  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "k") {
      e.preventDefault();
      input.focus();
      input.select();
    }
    if (e.key === "Escape" && document.activeElement === input) {
      input.value = "";
      applyFilter("", nodes, selections);
      input.blur();
    }
  });
  input.addEventListener("input", () => {
    applyFilter(input.value, nodes, selections);
  });
}

import { CLICK_EVENT } from "./constants.js";

function applyAttr(node, key, value) {
  if (key === "text") node.textContent = value;
  else if (key === "cls") node.className = value;
  else if (key === "style") node.setAttribute("style", value);
  else if (key === "onclick") node.addEventListener(CLICK_EVENT, value);
  else node.setAttribute(key, value);
}

export function el(tag, attrs, children) {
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

export function svgEl(tag, attrs) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  if (attrs)
    Object.keys(attrs).forEach((k) => {
      node.setAttribute(k, attrs[k]);
    });
  return node;
}

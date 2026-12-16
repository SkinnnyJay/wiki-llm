export function el(tag, attrs, children) {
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

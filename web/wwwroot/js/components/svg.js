export const svgElement = (name) => document.createElementNS("http://www.w3.org/2000/svg", name);

/** Loads an SVG file as an element, without the colours it carries for use on its own. */
export async function loadSvg(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  const svg = new DOMParser().parseFromString(await response.text(), "image/svg+xml").documentElement;
  svg.querySelector("style")?.remove();
  return document.importNode(svg, true);
}

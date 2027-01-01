/* <map-world>: what lies over the ground: density, names, and what is being drawn. Keeps them in place
   and hides names that would overlap. The server draws the <svg> inside it. */
import { MapPart } from "./map-part.js";

const number = (el, name) => parseFloat(el.style.getPropertyValue(name)) || 0;

export class MapWorld extends MapPart {
  #world; #labels;

  start() {
    const svg = this.querySelector("svg");
    svg.removeAttribute("viewBox");   // from here on the camera does the fitting
    this.#world = svg.querySelector("#world");
    this.#labels = [...svg.querySelectorAll("#labels text")].map((el) => ({
      el, x: number(el, "--x"), y: number(el, "--y"), halfWidth: el.textContent.length * (number(el, "--letter") || 3.4) + 4,
    }));
    this.on(this.map, "map:camera", (e) => this.#show(e.detail.zoomed));
  }

  #show(zoomed) {
    const { x, y, k } = this.map.camera;
    this.#world.setAttribute("transform", `translate(${x} ${y}) scale(${k})`);
    if (zoomed) this.#placeLabels();
  }

  /* Hide any label that would overlap one already placed. The names that lead
     somewhere come first in the document, then landmarks, so they win over suburb names. */
  #placeLabels() {
    const { k } = this.map.camera, placed = [];
    for (const l of this.#labels) {
      const x = l.x * k, y = l.y * k;
      const clash = placed.some((p) => Math.abs(p.x - x) < p.halfWidth + l.halfWidth && Math.abs(p.y - y) < 15);
      l.el.classList.toggle("hidden", clash);
      if (!clash) placed.push({ x, y, halfWidth: l.halfWidth });
    }
  }
}

customElements.define("map-world", MapWorld);

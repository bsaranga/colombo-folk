/* <mini-map src="...">: the whole region, with a frame around what is on screen. Click or
   drag to move the map. The server draws the <svg> inside it, with a dot for each district. */
import { MapPart } from "./map-part.js";
import { loadSvg } from "../svg.js";

export class MiniMap extends MapPart {
  #svg; #frame;

  start() {
    this.hidden = false;
    this.#svg = this.querySelector("svg");
    this.#frame = this.#svg.querySelector("rect");
    loadSvg(this.getAttribute("src")).then((svg) => this.#svg.querySelector("g").replaceChildren(...svg.childNodes), () => {});

    this.on(this.map, "map:camera", () => this.#show());
    this.on(this, "pointerdown", (e) => { this.setPointerCapture(e.pointerId); this.#goTo(e); });
    this.on(this, "pointermove", (e) => { if (this.hasPointerCapture(e.pointerId)) this.#goTo(e); });
  }

  #show() {
    const { bounds } = this.map, v = this.map.view(), unit = bounds.w / this.#svg.clientWidth;
    this.#svg.style.setProperty("--mpp", unit);
    // Never smaller than 10 pixels, so it can be found.
    const width = Math.max(v.right - v.left, unit * 10), height = Math.max(v.bottom - v.top, unit * 10);
    const box = { x: (v.left + v.right - width) / 2, y: (v.top + v.bottom - height) / 2, width, height };
    for (const [name, value] of Object.entries(box)) this.#frame.setAttribute(name, value);
    this.#frame.style.fillOpacity = width < bounds.w / 4 ? .5 : 0;   // easy to find when small, clear when large
  }

  #goTo(e) {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(this.#svg.getScreenCTM().inverse());
    this.map.lookAt(p.x, p.y);
  }
}

customElements.define("mini-map", MiniMap);

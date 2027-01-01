/* <map-world>: what stands on the ground. Keeps landmarks and buildings in place, loads
   their pictures and hides labels that would overlap.

   The server draws the <svg> inside it. Each landmark is a link; browsers do not allow
   custom elements inside SVG, so this one looks after all of them. */
import { MapPart } from "./map-part.js";

const RETRY = 3000;
const number = (el, name) => parseFloat(el.style.getPropertyValue(name)) || 0;

export class MapWorld extends MapPart {
  #world; #labels; #pictures;

  start() {
    const svg = this.querySelector("svg");
    svg.removeAttribute("viewBox");   // from here on the camera does the fitting
    this.#world = svg.querySelector("#world");
    this.#labels = [...svg.querySelectorAll("#labels text")].map((el) => ({
      el,
      x: number(el, "--x"), y: number(el, "--y"), grow: number(el, "--grow"), drop: number(el, "--drop"),
      halfWidth: el.textContent.length * 3.4 + 4,
    }));
    this.#pictures = [...svg.querySelectorAll("image[data-sources]")].map((el) => {
      const marker = el.closest("a");
      const box = Object.fromEntries(["x", "y", "width", "height"].map((name) => [name, +el.getAttribute(name)]));
      const sources = el.dataset.sources.split(", ").map((s) => { const [w, url] = s.split(" "); return { w: +w, url }; });
      return { el, box, sources, x: number(marker, "--x"), y: number(marker, "--y"), grow: number(marker, "--grow"), have: -1 };
    });
    this.on(this.map, "map:camera", (e) => this.#show(e.detail.zoomed));
  }

  #show(zoomed) {
    const { x, y, k } = this.map.camera;
    this.#world.setAttribute("transform", `translate(${x} ${y}) scale(${k})`);
    if (zoomed) this.#placeLabels();
    this.#loadPictures();
  }

  /* Loads each picture on screen at the size it is drawn, or larger when zoomed in. */
  #loadPictures() {
    const v = this.map.view(0.2), { k } = this.map.camera;
    for (const p of this.#pictures) {
      const size = Math.max(1, p.grow / k);
      const left = p.x + p.box.x * size, top = p.y + p.box.y * size;
      if (left > v.right || left + p.box.width * size < v.left || top > v.bottom || top + p.box.height * size < v.top) continue;
      const pixels = p.box.width * size * k * Math.min(devicePixelRatio, 2);
      const fitting = p.sources.findIndex((s) => s.w >= pixels);
      const want = fitting < 0 ? p.sources.length - 1 : fitting;
      if (want <= p.have) continue;
      const before = p.have;
      p.have = want;
      const image = new Image();
      image.src = p.sources[want].url;
      image.decode().then(
        () => { if (p.have === want) p.el.setAttribute("href", image.src); },
        () => { if (p.have === want) setTimeout(() => { p.have = before; this.map.refresh(); }, RETRY); });
    }
  }

  /* Hide any label that would overlap one already placed. Landmarks come first
     in the document, so they win over suburb names. */
  #placeLabels() {
    const { k } = this.map.camera, placed = [];
    for (const l of this.#labels) {
      const x = l.x * k;
      const y = l.y * k + Math.max(k, l.grow) * l.drop + (l.drop ? 12 : 0);
      const clash = placed.some((p) => Math.abs(p.x - x) < p.halfWidth + l.halfWidth && Math.abs(p.y - y) < 15);
      l.el.classList.toggle("hidden", clash);
      if (!clash) placed.push({ x, y, halfWidth: l.halfWidth });
    }
  }
}

customElements.define("map-world", MapWorld);

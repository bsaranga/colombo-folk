/* <map-ground>: loads the ground tiles that are on screen and joins them.

   Inside it: <script type="application/json"> with the levels of detail, far to near
   ({ size, until, tiles: { "column-row": address } }), and <svg><g></g></svg> to draw in.

   Files are asked for when they come into view and kept after that. Their addresses
   change with their content, so the browser also keeps them between visits. */
import { MapPart } from "./map-part.js";
import { loadSvg, svgElement } from "./svg.js";

const RETRY = 3000;
const TROUBLE = "Part of the map did not load. Trying again.";

export class MapGround extends MapPart {
  #layer; #levels;

  start() {
    this.#layer = this.querySelector("svg > g");
    this.#layer.replaceChildren();
    this.#levels = JSON.parse(this.querySelector("script").textContent).map((level) => ({
      ...level,
      layer: this.#layer.appendChild(svgElement("g")),
      state: new Map(),    // "column-row" -> "loading" or "ready"
      depths: new Map(),   // layer number -> its element
    }));
    this.on(this.map, "map:camera", () => this.#show());
  }

  /* Shows the level made for this zoom. Until all of it has arrived, whatever is there
     from the other levels stays: coarser below, finer on top. */
  #show() {
    const { x, y, k } = this.map.camera;
    this.#layer.setAttribute("transform", `translate(${x} ${y}) scale(${k})`);
    const wanted = this.#levels.find((level) => 1 / k >= level.until);
    this.#request(wanted, this.#tilesIn(wanted, this.map.view(0.2)));
    const complete = this.#tilesIn(wanted, this.map.view()).every((key) => wanted.state.get(key) === "ready");
    // Then fetch the overview, so that zooming out has something to show at once.
    if (complete) this.#request(this.#levels[0], Object.keys(this.#levels[0].tiles));
    for (const level of this.#levels) level.layer.style.display = level === wanted || !complete ? "" : "none";
  }

  #tilesIn({ size, tiles }, view) {
    const { bounds } = this.map, found = [];
    const span = (from, to, start) => [Math.floor((from - start) / size), Math.floor((to - start) / size)];
    const [c0, c1] = span(view.left, view.right, bounds.x), [r0, r1] = span(view.top, view.bottom, bounds.y);
    for (let c = Math.max(c0, 0); c <= c1 && c * size < bounds.w; c++) {
      for (let r = Math.max(r0, 0); r <= r1 && r * size < bounds.h; r++) {
        if (tiles[`${c}-${r}`]) found.push(`${c}-${r}`);
      }
    }
    return found;
  }

  #request(level, keys) {
    for (const key of keys) if (!level.state.has(key)) this.#load(level, key);
  }

  async #load(level, key) {
    level.state.set(key, "loading");
    try {
      const svg = await loadSvg(level.tiles[key]);
      for (const path of svg.querySelectorAll("path")) this.#depth(level, path).append(path);
      level.state.set(key, "ready");
      if (this.map.told === TROUBLE) this.map.tell("");
      this.map.refresh();
    } catch {
      setTimeout(() => { level.state.delete(key); this.map.refresh(); }, RETRY);
      this.map.tell(TROUBLE);
    }
  }

  /* The element that holds this path's layer from every tile. Layers are joined across
     tiles, not tiles side by side, so that no seams show between them. */
  #depth(level, path) {
    const z = +path.dataset.z;
    let group = level.depths.get(z);
    if (!group) {
      group = svgElement("g");
      group.dataset.z = z;
      const lying = path.parentNode.getAttribute("transform");   // drawn flat on the ground
      if (lying) group.setAttribute("transform", lying);
      level.depths.set(z, group);
      level.layer.insertBefore(group, [...level.layer.children].find((g) => +g.dataset.z > z) ?? null);
    }
    return group;
  }
}

customElements.define("map-ground", MapGround);

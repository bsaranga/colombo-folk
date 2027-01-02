/* <hotspot-circle slug reach>: places a hotspot on the map and writes it into the form around it.
   slug is empty for one that has not been saved yet. reach: how many spreads the heat is drawn out to.

   The server renders its content: a hidden "at" field ("lat lon"), the numbers "peak" (%) and
   "spread" (metres), and a line of help with data-help.

   Tap the map to put a new one there. Drag the middle to move it, and the knob on the ring, which
   is one spread from the middle, to make it wider or narrower. */
import { MapPart } from "./map-part.js";
import { svgElement } from "../svg.js";

const TINY = 20;      // pixels; a ring smaller than this is brought closer
const HELP = { empty: "Tap the map where the middle is.", placed: "Drag the middle to move it, or the knob on the ring to change the spread." };

export class HotspotCircle extends MapPart {
  #middle = null;     // on the map
  #saved;             // its circle in the heat as it was saved, if it was
  #circle = svgElement("circle");
  #ring = svgElement("circle");
  #knobs = { middle: svgElement("circle"), spread: svgElement("circle") };
  #handles; #fields; #help; #stage;

  start() {
    this.#fields = Object.fromEntries(["at", "peak", "spread"].map((name) => [name, this.querySelector(`[name=${name}]`)]));
    this.#help = this.querySelector("[data-help]");
    this.#stage = this.map.querySelector("#stage");
    const [lat, lon] = this.#fields.at.value.split(" ").map(Number);
    if (lon) this.#middle = this.map.projection.toWorld(lat, lon);

    // In the heat itself, so that it adds up with the others.
    const heat = this.map.querySelector("#heat"), slug = this.getAttribute("slug");
    this.#saved = slug ? [...heat.children].find((c) => c.dataset.slug === slug) : null;
    if (this.#saved) this.#saved.replaceWith(this.#circle); else heat.append(this.#circle);

    this.#handles = this.map.querySelector("#interactions").appendChild(svgElement("g"));
    this.#ring.setAttribute("class", "ring");
    for (const [name, knob] of Object.entries(this.#knobs)) knob.setAttribute("class", `knob ${name}`);
    this.#handles.append(this.#ring, this.#knobs.spread, this.#knobs.middle);

    if (!slug) this.#stage.dataset.unsaved = "";
    this.on(this.map, "map:tap", (e) => this.#tap(e));
    this.on(this, "input", () => { this.#stage.dataset.unsaved = ""; this.#show(); });
    // Before the map sees it, so that dragging a knob does not move the map as well.
    this.on(this.#knobs.middle, "pointerdown", (e) => this.#move(e));
    this.on(this.#knobs.spread, "pointerdown", (e) => this.#widen(e));
    this.#show();
    this.#bringIntoView();
  }

  stop() {
    if (this.#saved) this.#circle.replaceWith(this.#saved); else this.#circle.remove();
    this.#handles.remove();
    delete this.#stage.dataset.unsaved;
  }

  /** A number from the form, kept within what its field allows; the lowest while it is not a number. */
  #number(name) {
    const { value, min, max } = this.#fields[name];
    return Math.min(+max, Math.max(+min, parseFloat(value) || 0));
  }

  #tap(e) {
    if (!("unsaved" in this.#stage.dataset)) return;
    e.preventDefault();           // nothing opens or closes, or the changes would be lost
    if (!this.getAttribute("slug")) this.#place(e.detail);
  }

  #place({ x, y }) {
    this.#middle = { x, y };
    const { lat, lon } = this.map.projection.toWgs84(x, y);
    this.#fields.at.value = `${lat.toFixed(6)} ${lon.toFixed(6)}`;
    this.#stage.dataset.unsaved = "";
    this.#show();
  }

  #move(e) {
    if (e.button) return;
    const from = this.under(e), start = this.#middle;
    this.drag(e, (to) => this.#place({ x: start.x + to.x - from.x, y: start.y + to.y - from.y }));
  }

  #widen(e) {
    if (e.button) return;
    this.drag(e, (to) => {
      this.#fields.spread.value = Math.round(Math.hypot(to.x - this.#middle.x, to.y - this.#middle.y));
      this.#fields.spread.value = this.#number("spread");
      this.#stage.dataset.unsaved = "";
      this.#show();
    });
  }

  #show() {
    const spread = this.#number("spread"), at = this.#middle;
    const put = (circle, x, y, r) => Object.entries({ cx: x, cy: y, ...(r && { r }) }).forEach(([name, value]) => circle.setAttribute(name, value));
    for (const part of [this.#circle, this.#handles]) part.toggleAttribute("hidden", !at);
    if (at) {
      put(this.#circle, at.x, at.y, spread * this.getAttribute("reach"));
      put(this.#ring, at.x, at.y, spread);
      put(this.#knobs.middle, at.x, at.y);
      put(this.#knobs.spread, at.x + spread, at.y);
      this.#circle.setAttribute("opacity", this.#number("peak") / 100);
    }
    const help = at ? HELP.placed : HELP.empty;
    if (this.#help.textContent !== help) this.#help.textContent = help;
  }

  #bringIntoView() {
    const { map } = this, at = this.#middle, v = map.view(), spread = this.#number("spread");
    if (!at || (map.placed && spread * map.camera.k > TINY && at.x > v.left && at.x < v.right && at.y > v.top && at.y < v.bottom)) return;
    map.lookAt(at.x, at.y, Math.min(map.width, map.height) / (2 * spread * this.getAttribute("reach")));
  }
}

customElements.define("hotspot-circle", HotspotCircle);

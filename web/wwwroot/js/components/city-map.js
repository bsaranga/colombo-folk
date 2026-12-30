/* <city-map>: the camera. Pan, zoom, the start view and the coordinate readout. It knows
   nothing about places, ownership or rules; clicking a landmark is an ordinary link that
   htmx follows.

   screen = world * k + (x, y), where world units are metres and k is pixels per metre.

   Attributes: side, "starboard" or "larboard"; bounds "x y width height" and start "x y width", in map units; closest, the
   fewest map units across the screen; farthest, the share of the map on screen when zoomed
   all the way out; origin-e and origin-n, the UTM position of the map origin.

   For the parts inside it (map-part.js):
     camera, bounds, view(margin)        where the map is looking
     lookAt(x, y, k), refresh()          move it, or draw again
     select(href)                        point out a place; null for none
     tell(text)                          show a short message
     projection                          between the screen, the ground and GPS (projection.js)
     placed                              false until it is looking somewhere
   When the server replaces the map to show the other side, the new one looks at the same
   ground as the old one did.
   Events: "map:camera" on every drawn frame, detail.zoomed if the scale changed.
           "map:select", detail.href.
           "map:tap", a click on the map; detail.x and y in map units, detail.target. A part
           that uses the tap itself calls preventDefault: no link opens, no panel closes. */
import { createProjection } from "../projection.js";

const CLOSE_UP = 0.9;     // metres per pixel below which lane markings show
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

export class CityMap extends HTMLElement {
  static #left = null;   // where the last map on this page was looking, as seen from starboard
  camera = { x: 0, y: 0, k: 1 };
  #stage; #readout; #start; #listening;
  #turn = 1;
  #resumed = false;
  #frame = 0;
  #drawnK = 0;
  #width = 0;
  #pointers = new Map();
  #travelled = 0;

  connectedCallback() {
    const numbers = (name) => this.getAttribute(name).split(" ").map(Number);
    const [x, y, w, h] = numbers("bounds");
    this.bounds = { x, y, w, h };
    const [startX, startY, startWidth] = numbers("start");
    this.#start = { x: startX, y: startY, width: startWidth };
    this.projection = createProjection(...numbers("origin-e"), ...numbers("origin-n"), this.getAttribute("side") === "larboard");
    this.#turn = this.getAttribute("side") === "larboard" ? -1 : 1;
    this.#stage = this.querySelector("#stage");
    this.#readout = this.querySelector("#readout");
    this.#width = this.#stage.clientWidth;
    this.#listening = new AbortController();
    this.#listen();
    const controls = this.querySelector("#camera");
    controls.hidden = false;
    const left = CityMap.#left;
    this.#resumed = left !== null;
    if (left) this.lookAt(left.x * this.#turn, left.y * this.#turn, left.k);
    else this.goHome();
  }

  disconnectedCallback() {
    this.#listening.abort();
    cancelAnimationFrame(this.#frame);
    this.#frame = this.#drawnK = 0;
  }

  // --- for the parts ----------------------------------------------------------------
  /** False until it is looking somewhere on purpose, and not just at the start. */
  get placed() { return this.#resumed || this.#drawnK > 0; }

  /** Pixels per metre that show the same ground across every screen. */
  get homeK() { return this.#stage.clientWidth / this.#start.width; }

  get width() { return this.#stage.clientWidth; }
  get height() { return this.#stage.clientHeight; }

  /** What is on screen in map units, plus a margin as a share of the screen. */
  view(margin = 0) {
    const { x, y, k } = this.camera, mx = this.width * margin, my = this.height * margin;
    return {
      left: (-mx - x) / k, right: (this.width + mx - x) / k,
      top: (-my - y) / k, bottom: (this.height + my - y) / k,
    };
  }

  lookAt(x, y, k = this.camera.k) {
    const { camera } = this;
    camera.k = this.#limit(k);
    camera.x = this.width / 2 - x * camera.k;
    camera.y = this.height / 2 - y * camera.k;
    this.refresh();
  }

  goHome() { this.lookAt(this.#start.x, this.#start.y, this.homeK); }

  refresh() { this.#frame ||= requestAnimationFrame(() => this.#draw()); }

  select(href) { this.dispatchEvent(new CustomEvent("map:select", { detail: { href } })); }

  tell(text) { this.#readout.textContent = text; }
  get told() { return this.#readout.textContent; }

  // --- camera -----------------------------------------------------------------------
  get #maxK() { return this.width / this.getAttribute("closest"); }

  /** The scale that shows the "farthest" share of the map's area. */
  get #minK() {
    const share = +this.getAttribute("farthest");
    const across = this.width / this.bounds.w, down = this.height / this.bounds.h;   // scales that just fit
    const oneWay = Math.min(across, down) / share;   // cut off in one direction, all of it in the other
    return oneWay <= Math.max(across, down) ? oneWay : Math.sqrt((across * down) / share);
  }

  #limit(k) { return clamp(k, this.#minK, this.#maxK); }

  /** Keeps the edges of the map outside the screen, or centres it where it is smaller. */
  #within(offset, screen, start, size) {
    const spare = screen - size * this.camera.k;
    return spare > 0 ? spare / 2 - start * this.camera.k : clamp(offset, spare - start * this.camera.k, -start * this.camera.k);
  }

  #draw() {
    this.#frame = 0;
    const { camera, bounds } = this;
    camera.x = this.#within(camera.x, this.width, bounds.x, bounds.w);
    camera.y = this.#within(camera.y, this.height, bounds.y, bounds.h);
    const zoomed = camera.k !== this.#drawnK;
    if (zoomed) {
      this.#drawnK = camera.k;
      this.#stage.style.setProperty("--mpp", 1 / camera.k);
      this.#stage.toggleAttribute("data-near", 1 / camera.k < CLOSE_UP);
    }
    // Half a turn of the ground is half a turn of the screen.
    CityMap.#left = {
      x: ((this.width / 2 - camera.x) / camera.k) * this.#turn,
      y: ((this.height / 2 - camera.y) / camera.k) * this.#turn,
      k: camera.k,
    };
    this.dispatchEvent(new CustomEvent("map:camera", { detail: { zoomed } }));
  }

  /** Zooms while the point (sx, sy) of the screen stays where it is. */
  #zoomAt(factor, sx = this.width / 2, sy = this.height / 2) {
    const { camera } = this;
    const k = this.#limit(camera.k * factor);
    camera.x = sx - ((sx - camera.x) * k) / camera.k;
    camera.y = sy - ((sy - camera.y) * k) / camera.k;
    camera.k = k;
    this.refresh();
  }

  // --- input ------------------------------------------------------------------------
  #listen() {
    const { signal } = this.#listening;
    const stage = this.#stage;
    stage.addEventListener("pointerdown", (e) => this.#press(e), { signal });
    stage.addEventListener("click", (e) => this.#click(e), { signal, capture: true });
    stage.addEventListener("dragstart", (e) => e.preventDefault(), { signal });
    stage.addEventListener("wheel", (e) => this.#wheel(e), { signal, passive: false });
    window.addEventListener("pointermove", (e) => this.#move(e), { signal });
    window.addEventListener("pointerup", (e) => this.#release(e), { signal });
    window.addEventListener("pointercancel", (e) => this.#release(e), { signal });
    window.addEventListener("keydown", (e) => this.#key(e), { signal });
    window.addEventListener("resize", () => this.#resize(), { signal });
    this.querySelector("#camera").addEventListener("click", (e) => {
      const zoom = e.target.closest("[data-zoom]")?.dataset.zoom;
      if (zoom === "reset") this.goHome();
      else if (zoom) this.#zoomAt(+zoom);
    }, { signal });
    document.addEventListener("htmx:response:error", () => this.tell("That did not work. Please try again."), { signal });
    document.addEventListener("htmx:error", () => this.tell("No connection."), { signal });
  }

  #gesture() {
    const [a, b] = [...this.#pointers.values()];
    return b
      ? { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, spread: Math.hypot(a.x - b.x, a.y - b.y) }
      : { x: a.x, y: a.y, spread: 0 };
  }

  #press(e) {
    if (e.button) return;
    if (!this.#pointers.size) this.#travelled = 0;
    this.#pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  }

  #move(e) {
    const { camera } = this;
    if (!this.#pointers.has(e.pointerId)) {
      if (this.#stage.contains(e.target)) {
        const p = this.projection.toWgs84((e.clientX - camera.x) / camera.k, (e.clientY - camera.y) / camera.k);
        this.tell(`${p.lat.toFixed(5)}° N, ${p.lon.toFixed(5)}° E`);
      }
      return;
    }
    const before = this.#gesture();
    this.#pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const after = this.#gesture();
    camera.x += after.x - before.x;
    camera.y += after.y - before.y;
    this.#travelled += Math.hypot(after.x - before.x, after.y - before.y);
    if (before.spread && after.spread) {
      this.#travelled += Math.abs(after.spread - before.spread);
      this.#zoomAt(after.spread / before.spread, after.x, after.y);
    }
    this.#stage.classList.toggle("dragging", this.#travelled > 5);
    this.refresh();
  }

  #release(e) {
    this.#pointers.delete(e.pointerId);
    if (!this.#pointers.size) this.#stage.classList.remove("dragging");
  }

  // Captured, so the end of a drag never reaches the link under the pointer.
  #click(e) {
    const byPointer = e.detail > 0;   // Enter on a link also clicks, with detail 0
    const { camera } = this;
    const at = { x: (e.clientX - camera.x) / camera.k, y: (e.clientY - camera.y) / camera.k, target: e.target };
    if (byPointer && (this.#travelled > 5 || !this.dispatchEvent(new CustomEvent("map:tap", { detail: at, cancelable: true })))) {
      e.preventDefault();
      e.stopPropagation();
    } else if (!e.target.closest("a")) this.#closePanel();
  }

  #wheel(e) {
    e.preventDefault();
    const pixels = e.deltaY * (e.deltaMode === 1 ? 16 : 1);
    this.#zoomAt(Math.exp(-clamp(pixels, -120, 120) * (e.ctrlKey ? 0.01 : 0.002)), e.clientX, e.clientY);
  }

  #key(e) {
    if (e.target.closest?.("input, textarea, select")) return;   // typing
    if (e.key === "+" || e.key === "=") this.#zoomAt(1.4);
    else if (e.key === "-") this.#zoomAt(1 / 1.4);
    else if (e.key === "Escape") this.#closePanel();
  }

  /** Turning or resizing the screen keeps the same ground across it. */
  #resize() {
    const { camera } = this;
    const x = (this.#width / 2 - camera.x) / camera.k, y = (this.height / 2 - camera.y) / camera.k;
    const k = (camera.k * this.width) / this.#width;
    this.#width = this.width;
    this.lookAt(x, y, k);
  }

  #closePanel() { this.querySelector("[data-close]")?.click(); }
}

customElements.define("city-map", CityMap);

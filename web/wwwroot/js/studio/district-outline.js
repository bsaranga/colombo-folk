/* <district-outline>: draws the line round a district and writes it into the form around it.
   With `new`, the district has not been saved yet.

   The server renders its content: a hidden "corners" field ("lat lon, lat lon, ..."), buttons
   with data-do and a line of help with data-help.

   Draw: one tap a corner, then the first corner again, a right click or the button to finish.
   Change: drag a corner to move it, or a small knob between two corners to add one there. A
   corner dropped on the one beside it goes away. */
import { MapPart } from "./map-part.js";
import { svgElement } from "./svg.js";

const SAME = 12;      // pixels; corners closer than this are one
const HELP = {
  empty: "Draw a line round the district. It can be rough: a plot belongs to the district if most of it is inside.",
  draw: ["Tap the map where the line starts.", "Tap the next corner.", "Tap the next corner.", "Tap the next corner. Tap the first one again to finish."],
  change: "Drag a corner, or a small knob to add one. Drop a corner on the next one to remove it.",
};

export class DistrictOutline extends MapPart {
  #corners = [];      // on the ground, in metres
  #before = [];       // the corners from before drawing began
  #mode = null;       // "draw" or "change"
  #pointer = null;    // where the next corner would go
  #layer; #field; #help; #stage;

  start() {
    this.#field = this.querySelector("[name=corners]");
    this.#help = this.querySelector("[data-help]");
    this.#stage = this.map.querySelector("#stage");
    this.#layer = this.map.querySelector("#interactions").appendChild(svgElement("g"));
    const { ground } = this.map.projection;
    this.#corners = this.#field.value.split(",").filter((c) => c.trim()).map((c) => ground.fromWgs84(...c.trim().split(/\s+/).map(Number)));
    if (this.hasAttribute("new")) this.#stage.dataset.unsaved = "";

    this.on(this, "click", (e) => this.#press(e.target.closest("[data-do]")?.dataset.do));
    this.on(this.map, "map:tap", (e) => this.#tap(e));
    this.on(this.map, "map:camera", (e) => { if (e.detail.zoomed) this.#show(); });
    this.on(this.#stage, "pointermove", (e) => {
      if (this.#mode !== "draw" || e.pointerType === "touch") return;
      this.#pointer = this.#at(e);
      this.#show();
    });
    this.on(this.#stage, "contextmenu", (e) => {
      if (this.#mode !== "draw") return;
      e.preventDefault();
      if (e.pointerType !== "touch") this.#stop();
    });
    // Before the map sees it, so that dragging a knob does not move the map as well.
    this.on(this.#layer, "pointerdown", (e) => this.#grab(e));
    this.#show();
    this.#bringIntoView();
  }

  stop() {
    this.#layer.remove();
    delete this.#stage.dataset.drawing;
    delete this.#stage.dataset.unsaved;
  }

  #press(what) {
    if (!what) return;
    if (this.#mode === what) return this.#stop();
    if (this.#mode === "draw") this.#stop();
    this.#mode = what;
    if (what === "draw") {
      this.closest("section").querySelector("details")?.removeAttribute("open");      // the other way to begin
      this.#before = this.#corners;
      this.#corners = [];
    }
    this.#show();
  }

  #tap(e) {
    if (this.#mode || "unsaved" in this.#stage.dataset) e.preventDefault();      // nothing opens or closes, or the line would be lost
    if (this.#mode !== "draw") return;
    const corner = this.map.projection.ground.fromWorld(e.detail.x, e.detail.y);
    if (this.#corners.length > 2 && this.#same(corner, this.#corners[0])) return this.#stop();
    if (this.#corners.length && this.#same(corner, this.#corners.at(-1))) return;       // a double click
    this.#corners.push(corner);
    this.#save();
  }

  /** Ends drawing or changing. A line with too few corners is given up for the one before it. */
  #stop() {
    if (this.#mode === "draw" && this.#corners.length < 3) this.#corners = this.#before;
    this.#mode = this.#pointer = null;
    this.#save();
  }

  #grab(e) {
    const knob = e.target.closest("circle");
    if (!knob || e.button || this.#mode !== "change") return;
    e.stopPropagation();
    const i = +knob.dataset.corner, from = this.#at(e);
    if (knob.classList.contains("between")) this.#corners.splice(i, 0, from);
    const start = this.#corners[i], dragging = new AbortController(), { signal } = dragging;
    // On the window, because the knob itself is drawn anew at every step.
    window.addEventListener("pointermove", (next) => {
      if (next.pointerId !== e.pointerId) return;
      const to = this.#at(next);
      this.#corners[i] = { e: start.e + to.e - from.e, n: start.n + to.n - from.n };
      this.#save();
    }, { signal });
    for (const type of ["pointerup", "pointercancel"]) window.addEventListener(type, () => {
      dragging.abort();
      const count = this.#corners.length;
      if (count > 3 && [i + 1, i + count - 1].some((k) => this.#same(this.#corners[i], this.#corners[k % count]))) this.#corners.splice(i, 1);
      this.#save();
    }, { signal });
  }

  #same(a, b) { return Math.hypot(a.e - b.e, a.n - b.n) * this.map.camera.k < SAME; }

  #at(e) {
    const { camera, projection } = this.map;
    return projection.ground.fromWorld((e.clientX - camera.x) / camera.k, (e.clientY - camera.y) / camera.k);
  }

  #save() {
    const { ground } = this.map.projection;
    const text = this.#mode === "draw" ? this.#field.value : this.#corners.map((c) => { const p = ground.toWgs84(c); return `${p.lat.toFixed(6)} ${p.lon.toFixed(6)}`; }).join(", ");
    if (text !== this.#field.value) this.#stage.dataset.unsaved = "";
    this.#field.value = text;
    this.#show();
  }

  #show() {
    const { ground } = this.map.projection, drawing = this.#mode === "draw", corners = this.#corners.map(ground.toWorld);
    const shown = drawing && this.#pointer && corners.length ? [...corners, ground.toWorld(this.#pointer)] : corners;
    const draw = (name, attributes) => {
      const el = svgElement(name);
      for (const [key, value] of Object.entries(attributes)) el.setAttribute(key, value);
      return el;
    };
    const parts = shown.length > 1 ? [draw("polygon", { points: shown.map((p) => `${p.x},${p.y}`).join(" ") })] : [];
    if (this.#mode === "change") corners.forEach((p, i) => {
      const q = corners[(i + 1) % corners.length];
      if (Math.hypot(p.x - q.x, p.y - q.y) * this.map.camera.k > 3 * SAME) parts.push(draw("circle", { class: "between", cx: (p.x + q.x) / 2, cy: (p.y + q.y) / 2, "data-corner": i + 1 }));
    });
    if (this.#mode) corners.forEach((p, i) => parts.push(draw("circle", { cx: p.x, cy: p.y, "data-corner": i })));
    this.#layer.replaceChildren(...parts);
    this.#layer.setAttribute("class", `outline${drawing ? " drawing" : ""}`);
    this.#stage.toggleAttribute("data-drawing", drawing);
    const button = (what) => this.querySelector(`[data-do=${what}]`);
    for (const what of ["draw", "change"]) button(what).setAttribute("aria-pressed", this.#mode === what);
    button("draw").textContent = drawing ? "Finish the line" : corners.length ? "Draw a new line" : "Draw the line";
    button("change").textContent = this.#mode === "change" ? "Done" : "Change the line";
    button("change").hidden = drawing || !corners.length;
    const help = drawing ? HELP.draw[Math.min(corners.length, 3)] : this.#mode ? HELP.change : corners.length ? "" : HELP.empty;
    if (this.#help.textContent !== help) this.#help.textContent = help;
  }

  #bringIntoView() {
    if (!this.#corners.length) return;
    const points = this.#corners.map((c) => this.map.projection.ground.toWorld(c)), v = this.map.view(), { map } = this;
    const xs = points.map((p) => p.x), ys = points.map((p) => p.y);
    const [left, right, top, bottom] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const tiny = Math.max(right - left, bottom - top) * map.camera.k < 120;
    if (!map.placed || tiny || left > v.right || right < v.left || top > v.bottom || bottom < v.top) {
      map.lookAt((left + right) / 2, (top + bottom) / 2, Math.min(map.width / (right - left), map.height / (bottom - top)) * .7);
    }
  }
}

customElements.define("district-outline", DistrictOutline);

/* <slot-outline>: draws a slot on the map and writes it into the form around it.

   The server renders its content: a hidden "corners" field ("lat lon, lat lon, ..."), a
   "height" field in metres, buttons with data-do and a line of help with data-help. The
   side from the first corner to the second is the front.

   Rectangle: two taps for the front, a third for the depth. Outline: one tap a corner,
   then a right click, the first corner again or the button to finish. Stopping before there
   are enough corners brings back what was there before. After that, drag a corner to move it, the
   inside to move everything, and the top knob to change the height. */
import { MapPart } from "./map-part.js";
import { svgElement } from "./svg.js";

const HELP = {
  empty: "Choose how to draw the slot, then tap the map.",
  rectangle: ["Tap one end of the front.", "Tap the other end of the front.", "Tap to set the depth."],
  outline: ["Tap one end of the front.", "Tap the other end of the front.", "Tap the next corner.", "Tap the next corner. Right-click or press Finish outline to stop."],
};
const minus = (a, b) => ({ e: a.e - b.e, n: a.n - b.n });
const plus = (a, b, t = 1) => ({ e: a.e + b.e * t, n: a.n + b.n * t });
const dot = (a, b) => a.e * b.e + a.n * b.n;
const length = (a) => Math.hypot(a.e, a.n);

export class SlotOutline extends MapPart {
  #corners = [];      // on the ground, in metres
  #tool = null;       // "rectangle" or "outline" while drawing
  #before = [];       // the corners from before drawing began
  #pointer = null;    // where the next corner would go
  #layer; #field; #height; #help; #stage;

  start() {
    this.#field = this.querySelector("[name=corners]");
    this.#height = this.querySelector("[name=height]");
    this.#help = this.querySelector("[data-help]");
    this.#stage = this.map.querySelector("#stage");
    this.#layer = this.map.querySelector("#interactions").appendChild(svgElement("g"));
    const { ground } = this.map.projection;
    this.#corners = this.#field.value.split(",").filter((c) => c.trim()).map((c) => ground.fromWgs84(...c.trim().split(/\s+/).map(Number)));

    this.on(this, "click", (e) => this.#press(e.target.closest("[data-do]")));
    this.on(this.#height, "input", () => this.#show());
    this.on(this.map, "map:tap", (e) => this.#tap(e));
    this.on(this.map, "map:camera", (e) => { if (e.detail.zoomed) this.#show(); });
    this.on(this.#stage, "pointermove", (e) => {
      if (!this.#tool || e.pointerType === "touch") return;
      this.#pointer = this.#at(e);
      this.#show();
    });
    this.on(this.#stage, "contextmenu", (e) => {
      if (!this.#tool) return;
      e.preventDefault();
      if (e.pointerType !== "touch") this.#stop();      // a long press is too easy to do by accident
    });
    // Before the map sees it, so that dragging a knob does not move the map as well.
    this.on(this.#layer, "pointerdown", (e) => this.#grab(e));
    this.#show();
    this.#bringIntoView();
  }

  stop() {
    this.#layer.remove();
    delete this.#stage.dataset.drawing;
  }

  // --- drawing ----------------------------------------------------------------------
  #press(button) {
    if (!button) return;
    if (button.dataset.do === "front") {
      if (!this.#tool && this.#corners.length) this.#corners.push(this.#corners.shift());
      this.#save();
      return;
    }
    if (this.#tool === button.dataset.do) return this.#stop();
    if (!this.#tool) this.#before = this.#corners;
    this.#tool = button.dataset.do;
    this.#corners = [];
    this.#pointer = null;
    this.#save();
  }

  #tap(e) {
    e.preventDefault();             // while a slot is open, taps never open or close anything
    if (!this.#tool || e.detail.target.closest?.(".outline")) return;
    const corner = this.map.projection.ground.fromWorld(e.detail.x, e.detail.y);
    const { length: count } = this.#corners;
    if (count && length(minus(corner, this.#corners[count - 1])) < 1) return;      // a double click
    if (this.#tool === "rectangle" && count === 2) {
      this.#corners = this.#rectangle(corner);
      if (this.#corners.length < 4) return;
      this.#finish();
    } else {
      this.#corners.push(corner);
      this.#save();
    }
  }

  /** No more corners: keeps an outline that has enough of them, otherwise gives up drawing. */
  #stop() {
    if (this.#tool === "rectangle" || this.#corners.length < 3) this.#corners = this.#before;
    this.#finish();
  }

  #finish() {
    this.#tool = this.#pointer = null;
    this.#save();
  }

  /** The rectangle on the front that has been drawn, as deep as the third corner says. */
  #rectangle(third) {
    const [a, b] = this.#corners, front = minus(b, a), size = length(front);
    const inward = { e: -front.n / size, n: front.e / size }, depth = dot(minus(third, b), inward);
    return Math.abs(depth) < 1 ? [a, b] : [a, b, plus(b, inward, depth), plus(a, inward, depth)];
  }

  // --- changing ---------------------------------------------------------------------
  #grab(e) {
    const knob = e.target.closest("circle, .ground");
    if (!knob || e.button) return;
    e.stopPropagation();
    if (this.#tool) {
      if (this.#tool === "outline" && knob.dataset.corner === "0" && this.#corners.length > 2) this.#finish();
      return;
    }
    const from = this.#at(e), corners = this.#corners, height = +this.#height.value || 1, y = e.clientY;
    const move = (e) => {
      const to = this.#at(e);
      if (knob.classList.contains("lift")) {
        const metres = height + (y - e.clientY) / this.map.camera.k / this.map.projection.rise;
        this.#height.value = Math.round(Math.min(400, Math.max(1, metres)) * 2) / 2;
      } else if (knob.dataset.corner) this.#corners = this.#moved(corners, +knob.dataset.corner, plus(corners[knob.dataset.corner], minus(to, from)));
      else this.#corners = corners.map((c) => plus(c, minus(to, from)));
      this.#save();
    };
    // On the window, because the knob itself is drawn anew at every step.
    const dragging = new AbortController(), end = () => dragging.abort();
    window.addEventListener("pointermove", (next) => { if (next.pointerId === e.pointerId) move(next); }, { signal: dragging.signal });
    for (const type of ["pointerup", "pointercancel"]) window.addEventListener(type, end, { signal: dragging.signal });
  }

  /** Moves one corner. A rectangle stays one: the opposite corner keeps its place. */
  #moved(corners, i, to) {
    const next = [...corners];
    next[i] = to;
    if (corners.length !== 4) return next;
    const along = minus(corners[1], corners[0]), across = minus(corners[3], corners[0]);
    const square = length(minus(plus(corners[1], across), corners[2])) < .5 && Math.abs(dot(along, across)) < .02 * length(along) * length(across);
    if (!square) return next;
    const opposite = corners[(i + 2) % 4], unit = { e: along.e / length(along), n: along.n / length(along) };
    const aside = plus(opposite, unit, dot(minus(to, opposite), unit)), rest = plus(opposite, minus(to, aside));
    // Which neighbour lies along the front's direction depends on the corner.
    next[(i + 1) % 4] = i % 2 ? aside : rest;
    next[(i + 3) % 4] = i % 2 ? rest : aside;
    return next.some((c, n) => length(minus(c, next[(n + 1) % 4])) < 2) ? this.#corners : next;
  }

  // --- showing ----------------------------------------------------------------------
  #at(e) {
    const { camera, projection } = this.map;
    return projection.ground.fromWorld((e.clientX - camera.x) / camera.k, (e.clientY - camera.y) / camera.k);
  }

  #save() {
    const { ground } = this.map.projection;
    this.#field.value = this.#tool ? "" : this.#corners.map((c) => { const p = ground.toWgs84(c); return `${p.lat.toFixed(7)} ${p.lon.toFixed(7)}`; }).join(", ");
    this.#show();
  }

  #show() {
    const { projection } = this.map, { length: count } = this.#corners;
    let shown = this.#corners;
    if (this.#tool && this.#pointer && count) shown = this.#tool === "rectangle" && count === 2 ? this.#rectangle(this.#pointer) : [...shown, this.#pointer];
    const base = shown.map((c) => projection.ground.toWorld(c)), rise = (+this.#height.value || 0) * projection.rise;
    const draw = (name, attributes, text) => {
      const el = svgElement(name);
      for (const [key, value] of Object.entries(attributes)) el.setAttribute(key, value);
      if (text) el.textContent = text;
      return el;
    };
    const list = (points) => points.map((p) => `${p.x},${p.y}`).join(" ");
    const top = base.map((p) => ({ x: p.x, y: p.y - rise })), parts = [];
    if (base.length > 2) {
      parts.push(draw("polygon", { class: "ground", points: list(base) }));
      base.forEach((p, i) => parts.push(draw("line", { x1: p.x, y1: p.y, x2: top[i].x, y2: top[i].y, "pointer-events": "none" })));
      parts.push(draw("polygon", { points: list(top) }));
    }
    if (base.length > 1) {
      const [a, b] = base, unit = 1 / this.map.camera.k;
      parts.push(draw("line", { class: "front", x1: a.x, y1: a.y, x2: b.x, y2: b.y }));
      parts.push(draw("text", { transform: `translate(${(a.x + b.x) / 2} ${(a.y + b.y) / 2 + 20 * unit}) scale(${unit})` }, "Front"));
    }
    this.#corners.forEach((_, i) => parts.push(draw("circle", { cx: base[i].x, cy: base[i].y, "data-corner": i })));
    if (!this.#tool && count > 2) {
      const middle = (axis) => top.reduce((sum, p) => sum + p[axis], 0) / top.length;
      parts.push(draw("circle", { class: "lift", cx: middle("x"), cy: middle("y") }));
    }
    this.#layer.replaceChildren(...parts);
    this.#layer.setAttribute("class", this.#tool ? "outline drawing" : "outline");
    this.#stage.toggleAttribute("data-drawing", !!this.#tool);
    for (const button of this.querySelectorAll("[data-do]")) {
      if (button.dataset.do === "front") button.disabled = !!this.#tool || count < 3;
      else button.setAttribute("aria-pressed", button.dataset.do === this.#tool);
      if (button.dataset.do === "outline") button.textContent = this.#tool === "outline" && count > 2 ? "Finish outline" : "Draw outline";
    }
    const sizes = () => shown.slice(0, count === 4 ? 2 : 1).map((c, i) => Math.round(length(minus(shown[i + 1], c))));
    const help = this.#tool ? HELP[this.#tool][Math.min(count, HELP[this.#tool].length - 1)] : count
      ? `Front ${sizes()[0]} m${count === 4 ? `, side ${sizes()[1]} m` : ""}. Drag the corners, the inside or the yellow knob.` : HELP.empty;
    if (this.#help.textContent !== help) this.#help.textContent = help;
  }

  #bringIntoView() {
    if (!this.#corners.length) return;
    const points = this.#corners.map((c) => this.map.projection.ground.toWorld(c)), v = this.map.view();
    const xs = points.map((p) => p.x), ys = points.map((p) => p.y);
    const [left, right, top, bottom] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const tiny = (right - left) * this.map.camera.k < 40;
    if (!this.map.placed || tiny || left < v.left || right > v.right || top < v.top || bottom > v.bottom) {
      this.map.lookAt((left + right) / 2, (top + bottom) / 2, Math.max(this.map.camera.k, this.map.homeK));
    }
  }
}

customElements.define("slot-outline", SlotOutline);

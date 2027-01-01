/* <land-plots src href colours>: draws the land on a canvas: districts in their colours, plots
   under a blue overlay, and parcels once they are large enough to see. Tapping a plot opens its page.

   src: address of the plots, see Land.ToDrawing. href: where the page of a plot is, without
   its id; if empty, tapping one does nothing. colours: of the districts, by number. The checkboxes
   in #layers say what to show. Each section of the studio remembers its own.

   <land-focus plot="...">: marks a plot for as long as this is on the page. */
import { MapPart } from "./map-part.js";

const PARCELS = 2.6, FRONTS = .9;       // metres per pixel below which parcels and their fronts show
const RETRY = 3000;

export class LandPlots extends MapPart {
  static #known = {};                 // the plots that were read last, for the next map on this page
  static #chosen = {};                // what to show, by section
  #shown; #canvas; #pen; #stage; #colours; #ink; #accent; #blue;
  #plots = [];
  #marked = null;

  start() {
    this.#canvas = this.querySelector("canvas");
    this.#pen = this.#canvas.getContext("2d");
    this.#stage = this.map.querySelector("#stage");
    this.#colours = this.getAttribute("colours").split(" ");
    const style = getComputedStyle(this);
    [this.#ink, this.#accent, this.#blue] = ["--map-label", "--map-accent", "--plot"].map((name) => style.getPropertyValue(name));
    this.#shown = LandPlots.#chosen[this.map.getAttribute("section")] ??= {};
    for (const box of this.map.querySelectorAll("#layers input")) {
      box.checked = this.#shown[box.value] ??= box.checked;
      this.on(box, "change", () => { this.#shown[box.value] = box.checked; this.#draw(); });
    }
    this.on(this.map, "map:camera", () => this.#draw());
    this.on(this.map, "map:tap", (e) => this.#tap(e));
    this.#load();
  }

  /** Marks a plot and brings it into view, or none with null. */
  mark(id) {
    this.#marked = id;
    const plot = this.#plots.find((p) => p.id === id);
    if (plot) {
      const { west, east, top, bottom } = plot, v = this.map.view(), { k } = this.map.camera;
      if (!this.map.placed || west > v.right || east < v.left || top > v.bottom || bottom < v.top || Math.max(east - west, bottom - top) * k < 24) {
        this.map.lookAt((west + east) / 2, (top + bottom) / 2, Math.min(this.map.width / (east - west), this.map.height / (bottom - top)) / 2.5);
      }
    }
    this.map.refresh();
  }

  async #load() {
    const src = this.getAttribute("src");
    try {
      if (LandPlots.#known.src !== src) {
        const response = await fetch(src);
        if (!response.ok) throw new Error(response.status);
        LandPlots.#known = { src, plots: (await response.json()).map(prepared) };
      }
      if (!this.isConnected) return;
      this.#plots = LandPlots.#known.plots;
      this.mark(this.#marked);
    } catch {
      this.map.tell("The plots did not load. Trying again.");
      setTimeout(() => this.isConnected && this.#load(), RETRY);
    }
  }

  #draw() {
    const { x, y, k } = this.map.camera, { width, height } = this.map, sharp = Math.min(devicePixelRatio, 2);
    const canvas = this.#canvas, pen = this.#pen, shown = this.#shown, v = this.map.view();
    if (canvas.width !== Math.round(width * sharp) || canvas.height !== Math.round(height * sharp)) {
      canvas.width = Math.round(width * sharp);
      canvas.height = Math.round(height * sharp);
    }
    pen.setTransform(1, 0, 0, 1, 0, 0);
    pen.clearRect(0, 0, canvas.width, canvas.height);
    pen.setTransform(k * sharp, 0, 0, k * sharp, x * sharp, y * sharp);
    const seen = this.#plots.filter((p) => p.west < v.right && p.east > v.left && p.top < v.bottom && p.bottom > v.top);
    const close = shown.parcels && 1 / k < PARCELS;
    const stroke = (path, colour, pixels, alpha) => { pen.globalAlpha = alpha; pen.strokeStyle = colour; pen.lineWidth = pixels / k; pen.stroke(path); };
    const fill = (path, colour, alpha) => { pen.globalAlpha = alpha; pen.fillStyle = colour; pen.fill(path, "evenodd"); };
    pen.lineJoin = "round";
    const edge = Math.min(1.75, Math.max(.4, 3 * k));           // thinner from far away, or it hides the streets
    for (const p of seen) {
      if (shown.colours && p.district >= 0) fill(p.shape, this.#colours[p.district], p.parcels && !close ? .6 : .38);
      if (shown.plots) fill(p.shape, this.#blue, .5);
      if (p.parcels && close) {
        fill(p.parcels, "#fffaf0", .55);
        stroke(p.parcels, this.#ink, 1, .55);
        if (1 / k < FRONTS) stroke(p.fronts, this.#ink, 2.5, .8);
      }
      if (shown.plots) stroke(p.shape, this.#blue, edge, 1);
      if (p.kept && shown.parcels) { fill(p.kept, "#c06f50", .8); stroke(p.kept, this.#ink, 1, .8); }
    }
    const marked = this.#marked && seen.find((p) => p.id === this.#marked);
    if (marked) { stroke(marked.shape, this.#ink, 6, .9); stroke(marked.shape, this.#accent, 3.5, 1); }
  }

  #tap(e) {
    if (!this.getAttribute("href") || "drawing" in this.#stage.dataset || "unsaved" in this.#stage.dataset || e.detail.target.closest("a")) return;
    const { x, y } = e.detail, pen = this.#pen;
    pen.setTransform(1, 0, 0, 1, 0, 0);
    const plot = this.#plots.find((p) => p.west <= x && p.east >= x && p.top <= y && p.bottom >= y && pen.isPointInPath(p.shape, x, y, "evenodd"));
    if (!plot) return;
    e.preventDefault();
    // An ordinary link, which htmx follows like any other.
    const link = document.createElement("a");
    link.href = this.getAttribute("href") + plot.id;
    link.setAttribute("hx-get", link.getAttribute("href"));
    link.hidden = true;
    this.querySelector("a")?.remove();
    this.append(link);
    window.htmx?.process(link);
    link.click();
  }
}

/** A plot with its shapes ready to draw. On the map y points south. */
function prepared({ id, district, outline, kept, parcels }) {
  const path = (rings, draw) => {
    if (!rings.length) return null;
    const made = new Path2D();
    for (const ring of rings) draw(made, ring);
    return made;
  };
  const closed = (made, ring) => { ring.forEach(([e, n], i) => (i ? made.lineTo(e, -n) : made.moveTo(e, -n))); made.closePath(); };
  const front = (made, [[e, n], [e2, n2]]) => { made.moveTo(e, -n); made.lineTo(e2, -n2); };
  const es = outline[0].map((c) => c[0]), ns = outline[0].map((c) => c[1]);
  return {
    id, district, west: Math.min(...es), east: Math.max(...es), top: -Math.max(...ns), bottom: -Math.min(...ns),
    shape: path(outline, closed), kept: path(kept.map((k) => k.outline), closed), parcels: path(parcels, closed), fronts: path(parcels, front),
  };
}

export class LandFocus extends MapPart {
  #layer;
  start() {
    this.#layer = this.map.querySelector("land-plots");
    this.#layer?.mark(this.getAttribute("plot"));
  }
  stop() { this.#layer?.mark(null); }
}

customElements.define("land-plots", LandPlots);
customElements.define("land-focus", LandFocus);

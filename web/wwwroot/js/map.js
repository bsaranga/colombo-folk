/* The camera: pan, zoom, and level of detail. Nothing here knows about places,
   ownership or rules; clicking a landmark is an ordinary link that htmx follows.

   screen = world * k + (x, y), where world units are metres and k is pixels per metre. */
"use strict";

(function () {
  const stage = document.getElementById("stage");
  if (!stage) return;   // error pages have no map

  const panel = document.getElementById("panel");
  const readout = document.getElementById("readout");
  const controls = document.getElementById("camera");
  const game = document.getElementById("game");
  const markers = [...game.querySelectorAll("a[href]")];   // landmarks and buildings
  const labels = [...game.querySelectorAll("#labels text")];
  const layers = [game.querySelector("#world")];   // geography joins once htmx has loaded it
  const MAX_K = 14;                  // 14 px per metre: a single building
  const DETAIL_STEPS = [7, 3, 0.9];  // metres per pixel at which more detail appears

  const projection = createProjection(+stage.dataset.originE, +stage.dataset.originN);
  const [bx, by, bw, bh] = stage.dataset.bounds.split(" ").map(Number);
  const bounds = { x: bx, y: by, w: bw, h: bh };
  game.removeAttribute("viewBox");   // from here on the camera does the fitting
  controls.hidden = false;

  const camera = { x: 0, y: 0, k: 1 };
  let shownK = 0;
  let frame = 0;

  const fitK = () => Math.min(stage.clientWidth / bounds.w, stage.clientHeight / bounds.h) * 0.94;
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const number = (el, name) => parseFloat(el.style.getPropertyValue(name)) || 0;

  // --- camera ---------------------------------------------------------------
  function render() {
    frame = 0;
    // Keep the middle of the screen over the map so it cannot be lost.
    const cx = stage.clientWidth / 2, cy = stage.clientHeight / 2;
    camera.x = clamp(camera.x, cx - (bounds.x + bounds.w) * camera.k, cx - bounds.x * camera.k);
    camera.y = clamp(camera.y, cy - (bounds.y + bounds.h) * camera.k, cy - bounds.y * camera.k);
    const transform = `translate(${camera.x} ${camera.y}) scale(${camera.k})`;
    for (const layer of layers) layer.setAttribute("transform", transform);
    if (camera.k !== shownK) {
      shownK = camera.k;
      const mpp = 1 / camera.k;
      stage.style.setProperty("--mpp", mpp);
      stage.dataset.detail = DETAIL_STEPS.filter((step) => mpp < step).length;
      placeLabels();
    }
  }
  const requestRender = () => { frame ||= requestAnimationFrame(render); };

  function zoomAt(factor, sx, sy) {
    const k = clamp(camera.k * factor, fitK() * 0.8, MAX_K);
    camera.x = sx - ((sx - camera.x) * k) / camera.k;
    camera.y = sy - ((sy - camera.y) * k) / camera.k;
    camera.k = k;
    requestRender();
  }

  function resetView() {
    // Show the whole map, or on a tall phone screen a closer view of the centre.
    const whole = fitK(), tall = (stage.clientHeight / bounds.h) * 0.6;
    const home = tall > whole ? projection.toWorld(6.925, 79.86)
      : { x: bounds.x + bounds.w / 2, y: bounds.y + bounds.h / 2 };
    camera.k = Math.max(whole, tall);
    camera.x = stage.clientWidth / 2 - home.x * camera.k;
    camera.y = stage.clientHeight / 2 - home.y * camera.k;
    requestRender();
  }

  /* Hide any label that would overlap one already placed. Landmarks come first
     in the document, so they win over suburb names. */
  const labelInfo = labels.map((el) => ({
    el,
    x: number(el, "--x"), y: number(el, "--y"), grow: number(el, "--grow"), drop: number(el, "--drop"),
    halfWidth: el.textContent.length * 3.4 + 4,
  }));
  function placeLabels() {
    const placed = [];
    for (const l of labelInfo) {
      const x = l.x * camera.k;
      const y = l.y * camera.k + Math.max(camera.k, l.grow) * l.drop + (l.drop ? 12 : 0);
      const clash = placed.some((p) => Math.abs(p.x - x) < p.halfWidth + l.halfWidth && Math.abs(p.y - y) < 15);
      l.el.classList.toggle("hidden", clash);
      if (!clash) placed.push({ x, y, halfWidth: l.halfWidth });
    }
  }

  // --- after htmx has changed the page --------------------------------------------
  function adoptGeography() {
    const svg = stage.querySelector("#geography-layer > svg");
    if (!svg || layers.length > 1) return;
    svg.removeAttribute("viewBox");
    layers.push(svg.querySelector("#geography"));
    requestRender();
  }

  /* The panel is what the server says is selected. Mark the same thing on the map
     and bring it into view if it is off screen or too small to see. */
  function followPanel() {
    const href = panel.querySelector("[data-place]")?.dataset.place;
    for (const el of markers) {
      if (el.getAttribute("href") !== href) { el.removeAttribute("aria-current"); continue; }
      if (el.hasAttribute("aria-current")) continue;
      el.setAttribute("aria-current", "page");
      const x = number(el, "--x") * camera.k + camera.x, y = number(el, "--y") * camera.k + camera.y;
      const margin = 60;
      const hidden = x < margin || y < margin || x > stage.clientWidth - margin || y > stage.clientHeight - margin;
      if (el.dataset.span && camera.k < closeK(el) / 3) zoomTo(el);
      else if (hidden) centreOn(el);
    }
  }

  // data-span is how many metres should fill the shorter side of the screen.
  const closeK = (el) => Math.min(MAX_K, Math.min(stage.clientWidth, stage.clientHeight) / (el.dataset.span || 3000));

  function zoomTo(el) {
    camera.k = Math.max(camera.k, closeK(el));
    centreOn(el);
  }

  function centreOn(el) {
    camera.x = stage.clientWidth / 2 - number(el, "--x") * camera.k;
    camera.y = stage.clientHeight / 2 - number(el, "--y") * camera.k;
    requestRender();
  }

  document.addEventListener("htmx:after:swap", () => { adoptGeography(); followPanel(); });
  document.addEventListener("htmx:response:error", () => { readout.textContent = "That did not work. Please try again."; });
  document.addEventListener("htmx:error", () => { readout.textContent = "No connection."; });

  // --- input --------------------------------------------------------------------
  const pointers = new Map();
  let travelled = 0;

  function gesture() {
    const [a, b] = [...pointers.values()];
    return b
      ? { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, spread: Math.hypot(a.x - b.x, a.y - b.y) }
      : { x: a.x, y: a.y, spread: 0 };
  }

  stage.addEventListener("pointerdown", (e) => {
    if (e.button) return;
    if (!pointers.size) travelled = 0;
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  });
  window.addEventListener("pointermove", (e) => {
    if (!pointers.has(e.pointerId)) {
      if (e.target.closest?.("#stage")) {
        const p = projection.toWgs84((e.clientX - camera.x) / camera.k, (e.clientY - camera.y) / camera.k);
        readout.textContent = `${p.lat.toFixed(5)}° N, ${p.lon.toFixed(5)}° E`;
      }
      return;
    }
    const before = gesture();
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const after = gesture();
    camera.x += after.x - before.x;
    camera.y += after.y - before.y;
    travelled += Math.hypot(after.x - before.x, after.y - before.y);
    if (before.spread && after.spread) {
      travelled += Math.abs(after.spread - before.spread);
      zoomAt(after.spread / before.spread, after.x, after.y);
    }
    stage.classList.toggle("dragging", travelled > 5);
    requestRender();
  });
  for (const type of ["pointerup", "pointercancel"]) {
    window.addEventListener(type, (e) => {
      pointers.delete(e.pointerId);
      if (!pointers.size) stage.classList.remove("dragging");
    });
  }
  const closePanel = () => panel.querySelector("[data-close]")?.click();
  // Capture, so the end of a drag never reaches the link under the pointer.
  stage.addEventListener("click", (e) => {
    const byPointer = e.detail > 0;   // Enter on a link also clicks, with detail 0
    if (byPointer && travelled > 5) { e.preventDefault(); e.stopPropagation(); }
    else if (!e.target.closest("a")) closePanel();
  }, true);
  stage.addEventListener("dragstart", (e) => e.preventDefault());
  stage.addEventListener("wheel", (e) => {
    e.preventDefault();
    const pixels = e.deltaY * (e.deltaMode === 1 ? 16 : 1);
    zoomAt(Math.exp(-clamp(pixels, -120, 120) * (e.ctrlKey ? 0.01 : 0.002)), e.clientX, e.clientY);
  }, { passive: false });

  const zoomCentre = (factor) => zoomAt(factor, stage.clientWidth / 2, stage.clientHeight / 2);
  window.addEventListener("keydown", (e) => {
    if (e.key === "+" || e.key === "=") zoomCentre(1.4);
    else if (e.key === "-") zoomCentre(1 / 1.4);
    else if (e.key === "Escape") closePanel();
  });
  controls.addEventListener("click", (e) => {
    const zoom = e.target.closest("[data-zoom]")?.dataset.zoom;
    if (zoom === "reset") resetView();
    else if (zoom) zoomCentre(+zoom);
  });
  window.addEventListener("resize", requestRender);

  resetView();
  adoptGeography();
  const selected = markers.find((el) => el.hasAttribute("aria-current"));
  if (selected) zoomTo(selected);   // arriving by a direct link: start near the place
})();

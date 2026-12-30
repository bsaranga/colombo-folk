/* The camera: pan, zoom, and loading what it can see. Nothing here knows about places,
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
  const world = game.querySelector("#world");
  const ground = document.querySelector("#geography > g");
  const minimap = document.getElementById("minimap");
  const MAX_K = 14;                  // 14 px per metre: a single building
  const TROUBLE = "Part of the map did not load. Trying again.";
  const CLOSE_UP = 0.9;              // metres per pixel below which lane markings show

  const projection = createProjection(+stage.dataset.originE, +stage.dataset.originN);
  const [bx, by, bw, bh] = stage.dataset.bounds.split(" ").map(Number);
  const bounds = { x: bx, y: by, w: bw, h: bh };
  const [startX, startY, startWidth] = stage.dataset.start.split(" ").map(Number);
  game.removeAttribute("viewBox");   // from here on the camera does the fitting
  controls.hidden = false;
  minimap.removeAttribute("hidden");

  const camera = { x: 0, y: 0, k: 1 };
  let shownK = 0;
  let frame = 0;

  let shownWidth = stage.clientWidth;

  const homeK = () => stage.clientWidth / startWidth;   // the same ground across every screen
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
    world.setAttribute("transform", transform);
    ground.setAttribute("transform", transform);
    if (camera.k !== shownK) {
      shownK = camera.k;
      const mpp = 1 / camera.k;
      stage.style.setProperty("--mpp", mpp);
      stage.toggleAttribute("data-close", mpp < CLOSE_UP);
      placeLabels();
    }
    showTiles();
    showPictures();
    showOnMinimap();
  }
  const requestRender = () => { frame ||= requestAnimationFrame(render); };

  function zoomAt(factor, sx, sy) {
    const k = clamp(camera.k * factor, fitK() * 0.8, MAX_K);
    camera.x = sx - ((sx - camera.x) * k) / camera.k;
    camera.y = sy - ((sy - camera.y) * k) / camera.k;
    camera.k = k;
    requestRender();
  }

  function lookAt(x, y, k) {
    camera.k = k;
    camera.x = stage.clientWidth / 2 - x * k;
    camera.y = stage.clientHeight / 2 - y * k;
    requestRender();
  }

  // --- loading ------------------------------------------------------------------
  /* Files are asked for when they come into view and kept after that. Their addresses
     change with their content, so the browser also keeps them between visits. */
  function view(margin) {
    const mx = stage.clientWidth * margin, my = stage.clientHeight * margin;
    return {
      left: (-mx - camera.x) / camera.k, right: (stage.clientWidth + mx - camera.x) / camera.k,
      top: (-my - camera.y) / camera.k, bottom: (stage.clientHeight + my - camera.y) / camera.k,
    };
  }

  async function loadSvg(url) {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`${url}: ${response.status}`);
    const svg = new DOMParser().parseFromString(await response.text(), "image/svg+xml").documentElement;
    svg.querySelector("style")?.remove();   // only for the file on its own
    return document.importNode(svg, true);
  }

  const levels = JSON.parse(document.getElementById("levels").textContent).map((level) => {
    const layer = ground.appendChild(document.createElementNS("http://www.w3.org/2000/svg", "g"));
    // state: "column-row" -> "loading" or "ready". depths: layer number -> its element.
    return { ...level, layer, state: new Map(), depths: new Map() };
  });

  function tilesIn(level, v) {
    const found = [];
    const span = (from, to, start) => [Math.floor((from - start) / level.size), Math.floor((to - start) / level.size)];
    const [c0, c1] = span(v.left, v.right, bounds.x), [r0, r1] = span(v.top, v.bottom, bounds.y);
    for (let c = Math.max(c0, 0); c <= c1 && c * level.size < bounds.w; c++) {
      for (let r = Math.max(r0, 0); r <= r1 && r * level.size < bounds.h; r++) {
        if (level.tiles[`${c}-${r}`]) found.push(`${c}-${r}`);
      }
    }
    return found;
  }

  /* The element that holds this path's layer from every tile. Layers are joined across
     tiles, not tiles side by side, so that no seams show between them. */
  function depth(level, path) {
    const z = +path.dataset.z;
    let group = level.depths.get(z);
    if (!group) {
      group = document.createElementNS("http://www.w3.org/2000/svg", "g");
      group.dataset.z = z;
      const lying = path.parentNode.getAttribute("transform");   // drawn flat on the ground
      if (lying) group.setAttribute("transform", lying);
      level.depths.set(z, group);
      level.layer.insertBefore(group, [...level.layer.children].find((g) => +g.dataset.z > z) ?? null);
    }
    return group;
  }

  async function loadTile(level, key) {
    level.state.set(key, "loading");
    try {
      const svg = await loadSvg(level.tiles[key]);
      for (const path of svg.querySelectorAll("path")) depth(level, path).append(path);
      level.state.set(key, "ready");
      if (readout.textContent === TROUBLE) readout.textContent = "";
      requestRender();
    } catch {
      setTimeout(() => { level.state.delete(key); requestRender(); }, 3000);   // try again
      readout.textContent = TROUBLE;
    }
  }

  /* Shows the level made for this zoom. Until all of it has arrived, whatever is there
     from the other levels stays: coarser below, finer on top. */
  function showTiles() {
    const wanted = levels.find((level) => 1 / camera.k >= level.until);
    for (const key of tilesIn(wanted, view(0.2))) if (!wanted.state.has(key)) loadTile(wanted, key);
    const complete = tilesIn(wanted, view(0)).every((key) => wanted.state.get(key) === "ready");
    // Then fetch the overview, so that zooming out has something to show at once.
    if (complete) for (const key in levels[0].tiles) if (!levels[0].state.has(key)) loadTile(levels[0], key);
    for (const level of levels) level.layer.style.display = level === wanted || !complete ? "" : "none";
  }

  const pictures = [...world.querySelectorAll("image[data-sources]")].map((el) => {
    const marker = el.closest("a");
    const box = Object.fromEntries(["x", "y", "width", "height"].map((name) => [name, +el.getAttribute(name)]));
    const sources = el.dataset.sources.split(", ").map((s) => { const [w, url] = s.split(" "); return { w: +w, url }; });
    return { el, box, sources, x: number(marker, "--x"), y: number(marker, "--y"), grow: number(marker, "--grow"), have: -1 };
  });

  /* Loads each picture on screen at the size it is drawn, or larger when zoomed in. */
  function showPictures() {
    const v = view(0.2);
    for (const p of pictures) {
      const size = Math.max(1, p.grow / camera.k);
      const left = p.x + p.box.x * size, top = p.y + p.box.y * size;
      if (left > v.right || left + p.box.width * size < v.left || top > v.bottom || top + p.box.height * size < v.top) continue;
      const pixels = p.box.width * size * camera.k * Math.min(devicePixelRatio, 2);
      const fitting = p.sources.findIndex((s) => s.w >= pixels);
      const want = fitting < 0 ? p.sources.length - 1 : fitting;
      if (want <= p.have) continue;
      const before = p.have;
      p.have = want;
      const image = new Image();
      image.src = p.sources[want].url;
      image.decode().then(
        () => { if (p.have === want) p.el.setAttribute("href", image.src); },
        () => { if (p.have === want) setTimeout(() => { p.have = before; requestRender(); }, 3000); });
    }
  }

  // --- minimap --------------------------------------------------------------------
  const frameOnMinimap = minimap.querySelector("rect");
  loadSvg(minimap.dataset.source).then((svg) => minimap.querySelector("g").append(...svg.childNodes), () => {});

  function showOnMinimap() {
    const v = view(0), unit = bounds.w / minimap.clientWidth;
    minimap.style.setProperty("--mpp", unit);
    // Never smaller than 10 pixels, so it can be found.
    const width = Math.max(v.right - v.left, unit * 10), height = Math.max(v.bottom - v.top, unit * 10);
    const box = { x: (v.left + v.right - width) / 2, y: (v.top + v.bottom - height) / 2, width, height };
    for (const [name, value] of Object.entries(box)) frameOnMinimap.setAttribute(name, value);
    frameOnMinimap.style.fillOpacity = width < bounds.w / 4 ? .5 : 0;   // easy to find when small, clear when large
  }

  function goToMinimap(e) {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(minimap.getScreenCTM().inverse());
    lookAt(p.x, p.y, camera.k);
  }
  minimap.addEventListener("pointerdown", (e) => { minimap.setPointerCapture(e.pointerId); goToMinimap(e); });
  minimap.addEventListener("pointermove", (e) => { if (minimap.hasPointerCapture(e.pointerId)) goToMinimap(e); });

  // --- labels -----------------------------------------------------------------------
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
      const tiny = el.classList.contains("building") && camera.k < homeK() / 3;   // buildings do not grow
      if (hidden || tiny) centreOn(el, tiny ? homeK() : camera.k);
    }
  }

  /* Puts the middle of the picture in the middle of the screen, so tall ones fit. */
  function centreOn(el, k) {
    const own = pictures.filter((p) => p.el.closest("a") === el);
    const top = Math.min(0, ...own.map((p) => p.box.y)), bottom = Math.max(0, ...own.map((p) => p.box.y + p.box.height));
    lookAt(number(el, "--x"), number(el, "--y") + ((top + bottom) / 2) * Math.max(1, number(el, "--grow") / k), k);
  }

  document.addEventListener("htmx:after:swap", followPanel);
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
    if (zoom === "reset") lookAt(startX, startY, homeK());
    else if (zoom) zoomCentre(+zoom);
  });
  // Turning or resizing the screen keeps the same ground across it.
  window.addEventListener("resize", () => {
    const x = (shownWidth / 2 - camera.x) / camera.k, y = (stage.clientHeight / 2 - camera.y) / camera.k;
    const k = clamp((camera.k * stage.clientWidth) / shownWidth, fitK() * 0.8, MAX_K);
    shownWidth = stage.clientWidth;
    lookAt(x, y, k);
  });

  const selected = markers.find((el) => el.hasAttribute("aria-current"));
  if (selected) centreOn(selected, homeK());   // arriving by a direct link: start at the place
  else lookAt(startX, startY, homeK());
})();

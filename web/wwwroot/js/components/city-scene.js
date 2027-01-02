/* <city-scene>: draws the city in 3D. The server's HTML inside it says what there is: the
   addresses of the files, and a link for every place that can be opened. It knows nothing
   about ownership or rules; tapping a place follows its link.

   The city comes in squares. Far away a building is a bare shape in its own colours; near the camera
   the same one has windows, doors and columns. ../city/ground.js draws the land, ../city/plants.js what grows on it,
   ../city/copies.js the buildings that stand in several places, and ../city/mirror.js what the water reflects.

   start="east north width"      what to show first, in metres
   stats                         say the zoom, the angle of the camera and how fast it draws, for development
   select(href)                  flies to a place; <map-focus> calls it
   look(east, north, distance, { up, turn })   puts the camera somewhere, angles in degrees
   goTo(east, north)             moves the middle of the view there; turnTo(heading) turns to a compass direction
   city:view                     event, whenever the view has changed: the middle of it (east, north), the heading in degrees
                                 from the north, where the camera is, and the corners of the ground on screen

   Metres all the way: x is east, y is up and z is south of the map origin. */
import * as THREE from "three";
import { OrbitControls } from "../three/controls/OrbitControls.js";
import { GLTFLoader } from "../three/loaders/GLTFLoader.js";
import { HDRLoader } from "../three/loaders/HDRLoader.js";
import { Copies } from "../city/copies.js";
import { Land } from "../city/ground.js";
import { Mirror } from "../city/mirror.js";
import { Plants } from "../city/plants.js";

const SUN = new THREE.Vector3(-.42, .52, .8).normalize();   // from the south-west, as in the photograph of the sky
const HAZE = 0xcfd8d8, OUTSIDE = 0x000000;                   // thin haze over distant land; nothing at all beyond the edge of the region, nor above it
const NEAREST = 200, FARTHEST = 2200;                         // zoomed all the way in and out: metres from the camera to the middle of the view
const FLATTEST = 10, STEEPEST = 50;                          // degrees that the camera looks down: 0 is along the horizon, 90 straight down
const VIEW = 6000;                                           // ground further from the camera than this does not count as on screen, when it looks along the horizon
const REACH = 2600;                                          // trees and the bare shapes of buildings are loaded this far from the middle of the view
const SHARP = [1900, 2900], BUSHES = [650, 1100];            // metres from the camera to where a square shows its streets in detail, or its undergrowth, and to where that is let go again
const AGAIN = 5000;                                          // milliseconds before a file that did not come is asked for again
const ABOVE = 3;                                             // metres that the camera stays above the ground
const DETAIL = 720, FORGET = 1500;                           // metres from the camera to where buildings get their windows, and to where those are let go again
const CLOSE = 4, CLOSEST = NEAREST * 1.1;                    // a landmark shows its details from this many times its size, or metres, away
const CALM = 1000 / 30;                                      // milliseconds between two pictures when only the water and the flags move
const STILL = matchMedia("(prefers-reduced-motion: reduce)");
const models = new GLTFLoader(), pictures = new THREE.TextureLoader();
const MASSES = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .9, shadowSide: THREE.DoubleSide });

export class CityScene extends HTMLElement {
  #about; #renderer; #camera; #controls; #scene; #sun; #resized; #listening; #flight; #signs = [];
  #squares = { ground: new Map(), things: new Map(), trees: new Map(), under: new Map(), masses: new Map(), tiles: new Map() }; #buildings = new THREE.Group(); #land; #plants; #copies; #mirror; #level = 0; #landmarks = []; #materials = new Map(); #changed = true;
  #grids = new Map(); #late = false; #frames = 0; #since = 0; #last = 0; #drawn = 0; #load = {}; #home = 1; #view = "";
  stats = {};

  connectedCallback() {
    const about = this.querySelector("script[type='application/json']");
    if (!about) return;                                      // the city has not been made yet
    this.#about = JSON.parse(about.textContent);
    const canvas = document.createElement("canvas");
    this.prepend(canvas);
    this.#renderer = new THREE.WebGLRenderer({ canvas, antialias: true, reversedDepthBuffer: true });
    this.#renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.#renderer.toneMapping = THREE.AgXToneMapping;
    this.#renderer.toneMappingExposure = 1.3;
    this.#renderer.shadowMap.enabled = true;
    this.#renderer.info.autoReset = false;                   // count the shadows too

    this.#scene = new THREE.Scene();
    this.#scene.background = new THREE.Color(OUTSIDE);
    this.#scene.fog = new THREE.Fog(HAZE, 2500, 16000);
    this.#scene.add(this.#buildings);
    this.#sun = new THREE.DirectionalLight(0xffdcae, 4.2);
    this.#sun.castShadow = true;
    this.#sun.shadow.mapSize.set(2048, 2048);
    this.#scene.add(this.#sun, this.#sun.target);

    this.#camera = new THREE.PerspectiveCamera(35, 1, 2, 9000);
    this.#controls = new OrbitControls(this.#camera, canvas);
    Object.assign(this.#controls, { screenSpacePanning: false, minDistance: NEAREST, maxDistance: FARTHEST, minPolarAngle: THREE.MathUtils.degToRad(90 - STEEPEST), maxPolarAngle: THREE.MathUtils.degToRad(90 - FLATTEST), enableDamping: true });
    this.#controls.mouseButtons = { LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.ROTATE };
    this.#controls.touches = { ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_ROTATE };
    this.#controls.addEventListener("start", () => this.#flight = null);
    this.#controls.addEventListener("change", () => this.#changed = true);         // the wheel moves the camera between two frames

    this.#landmarks = this.#about.landmarks.map((l) => {
      const spot = new THREE.Group();
      spot.position.set(l.east, l.up, -l.north);
      spot.rotation.y = THREE.MathUtils.degToRad(180 - l.faces);                 // unturned, the front looks south
      this.#scene.add(spot);
      return { ...l, spot, reach: Math.max(CLOSEST, l.radius * CLOSE), levels: {} };
    });
    this.#mirror = new Mirror(this.#renderer);
    this.#copies = new Copies(this.#about.models, this.#renderer, () => this.#changed = true);
    this.#scene.add(this.#copies.group);
    this.#signs = [...this.querySelectorAll("a[data-at]")].map((link) => {
      const [east, north, top, radius] = link.dataset.at.split(" ").map(Number);
      return { link, east, north, top, radius, at: new THREE.Vector3(east, top + 6, -north) };
    });
    this.#listening = new AbortController();
    this.#listen(canvas, this.#listening.signal);

    this.#resized = new ResizeObserver(() => {
      const { clientWidth: w, clientHeight: h } = canvas;
      if (!w || !h) return;
      this.#renderer.setSize(w, h, false);
      this.#camera.aspect = w / h;
      this.#camera.updateProjectionMatrix();
      this.#changed = true;
    });
    this.#resized.observe(canvas);

    this.goHome();
    this.#loadSky();
    this.#loadLand();
    this.#renderer.setAnimationLoop((now) => this.#frame(now));
  }

  disconnectedCallback() {
    if (!this.#about) return;
    this.#listening.abort();
    this.#resized.disconnect();
    this.#renderer.setAnimationLoop(null);
    this.#renderer.dispose();
  }

  // --- the camera ---------------------------------------------------------------------------
  goHome() {
    const [east, north, width] = this.getAttribute("start").split(" ").map(Number);
    this.#flight = null;
    this.look(east, north, this.#home = width * 1.1);
  }

  look(east, north, distance, { up = 38, turn = 45 } = {}) {
    const a = THREE.MathUtils.degToRad(turn), b = THREE.MathUtils.degToRad(up);
    this.#level = this.#height(east, north);
    this.#controls.target.set(east, this.#level, -north);
    this.#camera.position.set(east - Math.sin(a) * Math.cos(b) * distance, this.#level + Math.sin(b) * distance, -north + Math.cos(a) * Math.cos(b) * distance);
    this.#controls.update();
    this.#changed = true;
  }

  goTo(east, north) {
    const { target } = this.#controls, away = this.#camera.position.clone().sub(target);
    this.#flight = null;
    this.#level = this.#height(east, north);
    this.#camera.position.copy(target.set(east, this.#level, -north)).add(away);
    this.#changed = true;
  }

  turnTo(heading) { this.#flight = { heading }; }

  /* The compass direction that the camera looks in. */
  get #heading() {
    const { target } = this.#controls, { position } = this.#camera;
    return THREE.MathUtils.radToDeg(Math.atan2(target.x - position.x, position.z - target.z));
  }

  /* The degrees that it looks down: 0 is along the horizon. */
  get #angle() {
    return THREE.MathUtils.radToDeg(Math.asin((this.#camera.position.y - this.#controls.target.y) / this.#controls.getDistance()));
  }

  select(href) {
    const place = this.#signs.find(({ link }) => link.getAttribute("href") === href);
    for (const { link } of this.#signs) link.removeAttribute("aria-current");
    if (!place) return;
    place.link.setAttribute("aria-current", "page");
    const to = new THREE.Vector3(place.east, this.#height(place.east, place.north) + place.top * .4, -place.north), from = this.#camera.position.clone().sub(this.#controls.target);
    this.#flight = { to, away: from.setLength(THREE.MathUtils.clamp(Math.max(place.top * 3.2, place.radius * 4), NEAREST, FARTHEST)).add(to) };
  }

  #zoom(factor) {
    const to = this.#controls.target.clone(), from = this.#camera.position.clone().sub(to);
    this.#flight = { to, away: from.setLength(THREE.MathUtils.clamp(from.length() / factor, NEAREST, FARTHEST)).add(to) };
  }

  #fly() {
    const { to, away, heading } = this.#flight;
    const step = !this.#renderer.info.render.frame || STILL.matches ? 1 : .09;   // opened at its own address: be there already
    if (heading !== undefined) this.#turn(heading, step);
    else this.#approach(to, away, step);
    this.#changed = true;
  }

  #turn(heading, step) {
    const { target } = this.#controls, { position } = this.#camera;
    const left = THREE.MathUtils.euclideanModulo(heading - this.#heading + 180, 360) - 180, there = Math.abs(left) < .2;       // the short way round
    position.sub(target).applyAxisAngle(THREE.Object3D.DEFAULT_UP, -THREE.MathUtils.degToRad(there ? left : left * step)).add(target);
    if (there) this.#flight = null;
  }

  #approach(to, away, step) {
    this.#controls.target.lerp(to, step);
    this.#camera.position.lerp(away, step);
    if (this.#camera.position.distanceTo(away) < 1) this.#flight = null;
    this.#level = this.#height(this.#controls.target.x, -this.#controls.target.z);
  }

  /* Keeps the middle of the view on the map. */
  #stayInside() {
    const { edge } = this.#about, { target } = this.#controls, before = target.clone();
    for (let i = 1; i < edge.length; i++) {
      const [e, n] = edge[i - 1], [nextE, nextN] = edge[i];
      const length = Math.hypot(nextE - e, nextN - n), outE = (nextN - n) / length, outN = (e - nextE) / length;
      const beyond = (target.x - e) * outE + (-target.z - n) * outN;
      if (beyond > 0) { target.x -= beyond * outE; target.z += beyond * outN; }
    }
    this.#camera.position.add(target).sub(before);
  }

  #height(east, north) { return this.#land?.heights.at(east, north) ?? 0; }

  /* The view goes up and down with the ground, and the camera never goes into a hill. */
  #followGround() {
    const { target } = this.#controls, { position } = this.#camera, level = this.#height(target.x, -target.z);
    target.y += level - this.#level;
    position.y = Math.max(position.y + level - this.#level, this.#height(position.x, -position.z) + ABOVE);
    this.#level = level;
  }

  #listen(canvas, signal) {
    const close = () => this.querySelector("[data-close]")?.click();
    const tell = (text) => this.querySelector("#readout").textContent = text;
    let down = [0, 0];
    canvas.addEventListener("pointerdown", (e) => down = [e.clientX, e.clientY]);
    canvas.addEventListener("click", (e) => {
      if (Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return;      // the end of a drag
      const place = this.#placeAt(e.clientX / canvas.clientWidth * 2 - 1, 1 - e.clientY / canvas.clientHeight * 2);
      if (place) place.link.click(); else close();
    });
    window.addEventListener("keydown", (e) => {
      if (e.target.closest?.("input, textarea, select")) return;                 // typing
      if (e.key === "+" || e.key === "=") this.#zoom(1.4);
      else if (e.key === "-") this.#zoom(1 / 1.4);
      else if (e.key === "Escape") close();
    }, { signal });
    document.addEventListener("htmx:response:error", () => tell("That did not work. Please try again."), { signal });
    document.addEventListener("htmx:error", () => tell("No connection."), { signal });
  }

  /* The place whose building is at this point of the view, from -1 to 1 both ways. */
  #placeAt(x, y) {
    const ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(x, y), this.#camera);
    const [hit] = ray.intersectObjects([this.#buildings, this.#copies.group, ...this.#landmarks.map((l) => l.spot)]);
    if (!hit) return null;
    const far = (s) => Math.hypot(hit.point.x - s.east, hit.point.z + s.north);
    return this.#signs.filter((s) => far(s) < s.radius).sort((a, b) => far(a) - far(b))[0];
  }

  // --- drawing ------------------------------------------------------------------------------
  #frame(now) {
    if (this.#flight) this.#fly();
    const moved = this.#controls.update() || this.#changed;
    if (!moved && !this.#late) {                                                 // nothing moved, except perhaps the water and the flags
      if (this.#land) this.#mirror.prepare(this.#scene, this.#camera, [this.#land.group]);
      if (!STILL.matches && (this.#land?.flows(this.#camera) || this.#copies.waving)) {
        if (now - this.#drawn < CALM - 4) return;
        this.#draw(now, false);
        this.#count(now);
        return;
      }
      if (this.#frames >= 10) { this.#measure(this.#last); this.#tell(); }
      this.#frames = 0;
      this.#since = now;
      return;
    }
    this.#changed = false;
    this.#late = moved && this.#mirror.on;                                        // what it reflects has the shadows of the frame before: draw one more
    this.#stayInside();
    this.#followGround();
    this.#loadSquares();
    this.#plants?.update(this.#camera.position, this.#camera.getWorldDirection(new THREE.Vector3()));
    this.#showLandmarks();
    this.#copies.update(this.#camera);
    const { target } = this.#controls, reach = THREE.MathUtils.clamp(this.#camera.position.distanceTo(target) * 1.1, 80, 1500);
    Object.assign(this.#sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: 1, far: reach * 4 });
    this.#sun.shadow.camera.updateProjectionMatrix();
    this.#sun.shadow.normalBias = reach / 1500;
    this.#sun.target.position.copy(target);
    this.#sun.position.copy(SUN).multiplyScalar(reach * 2).add(target);
    this.#draw(now, true);
    this.#placeSigns();
    this.#tellView();
    this.#count(now);
  }

  /* Shadows only change when something other than the water and the flags has moved. */
  #draw(now, shadows) {
    this.#drawn = now;
    if (!STILL.matches) {
      this.#land?.flow(now / 1000);
      this.#copies.wave(now / 1000);
    }
    this.#renderer.shadowMap.autoUpdate = shadows;
    this.#renderer.info.reset();
    if (shadows && this.#land) {
      this.#mirror.angle = this.#land.shines(this.#camera) ? this.#angle : 90;
      if (this.#mirror.on) this.#mirror.draw(this.#scene, this.#camera, [this.#land.group]);
    }
    this.#renderer.render(this.#scene, this.#camera);
    const { calls, triangles } = this.#renderer.info.render;
    if (shadows) this.#load = { calls, triangles };
  }

  /* The ground on screen is where the lines through its corners come down, or a far point below them if they go up. */
  #tellView() {
    const { target } = this.#controls, { position } = this.#camera;
    const ground = [[-1, -1], [-1, 1], [1, 1], [1, -1]].map(([x, y]) => {
      const line = new THREE.Vector3(x, y, .5).unproject(this.#camera).sub(position), flat = Math.hypot(line.x, line.z);
      const far = Math.min(VIEW, line.y < 0 ? (position.y - target.y) * flat / -line.y : VIEW) / flat;
      return [position.x + line.x * far, -position.z - line.z * far];
    });
    this.dispatchEvent(new CustomEvent("city:view", { detail: { east: target.x, north: -target.z, heading: this.#heading, camera: [position.x, -position.z], ground } }));
  }

  /* The speed is measured twice a second, and when a movement ends. It is 30 at most while only the water and the flags move. Zoom and angle are told at once. */
  #count(now) {
    this.#frames++;
    this.#last = now;
    if (now - this.#since >= 500) this.#measure(now);
    this.#tell();
  }

  #measure(now) {
    const fps = Math.round(this.#frames * 1000 / (now - this.#since));
    this.stats = { fps, ...this.#load, squares: Object.fromEntries(Object.entries(this.#squares).map(([kind, of]) => [kind, [...of.values()].filter((s) => s.model).length])) };
    this.#frames = 0;
    this.#since = now;
  }

  /* At zoom 1 the camera is as far from the middle of the view as at the start, at .5 it is twice as far. The angle is 0
     when it looks along the horizon and 90 when it looks straight down. A narrow screen only shows the speed (city.css). */
  #tell() {
    if (!this.hasAttribute("stats")) return;
    const away = this.#controls.getDistance(), { fps, triangles } = this.stats;
    const where = `zoom ${(this.#home / away).toFixed(2)}× (${Math.round(away)} m), angle ${Math.round(this.#angle)}°, ${this.#about.buildings} buildings`;
    const speed = fps ? `${fps} fps` : "", load = fps ? `, ${(triangles / 1e6).toFixed(1)} million triangles` : "";
    const text = [fps ? `${where}, ` : where, speed, load];
    if (text.join("") === this.#view) return;
    this.#view = text.join("");
    this.querySelector("#readout").replaceChildren(...text.map((part, i) => Object.assign(document.createElement("span"), { textContent: part, className: i === 1 ? "speed" : "more" })));
  }

  /* Near signs first; one that would cover another is left out. */
  #placeSigns() {
    const { clientWidth: w, clientHeight: h } = this.#renderer.domElement, taken = [], spot = new THREE.Vector3();
    const sorted = this.#signs.map((s) => ({ ...s, far: s.at.distanceTo(this.#camera.position) })).sort((a, b) => a.far - b.far);
    for (const { link, at } of sorted) {
      spot.copy(at).project(this.#camera);
      const x = (spot.x + 1) / 2 * w, y = (1 - spot.y) / 2 * h, half = link.offsetWidth / 2 + 4;
      const ahead = at.clone().sub(this.#camera.position).dot(this.#camera.getWorldDirection(new THREE.Vector3())) > 0;
      const shown = ahead && x > -half && x < w + half && y > 0 && y < h && !taken.some((t) => Math.abs(t.x - x) < t.half + half && Math.abs(t.y - y) < 24);
      link.classList.toggle("placed", shown);
      if (!shown) continue;
      taken.push({ x, y, half });
      link.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -100%)`;
    }
  }

  // --- loading ------------------------------------------------------------------------------
  async #loadSky() {
    const sky = await new HDRLoader().loadAsync(this.#about.sky);
    sky.mapping = THREE.EquirectangularReflectionMapping;
    this.#scene.environment = new THREE.PMREMGenerator(this.#renderer).fromEquirectangular(sky).texture;
    this.#scene.environmentIntensity = .7;
    this.#changed = true;
  }

  /* The land with little detail, all of it at once. Squares get their own pictures as the camera comes near. */
  async #loadLand() {
    this.#land = await Land.load(this.#about.land, this.#mirror);
    this.#scene.add(this.#land.group);
    for (const sign of this.#signs) sign.at.y = sign.top + 6 + this.#height(sign.east, sign.north);
    this.#changed = true;
    this.#plants = await Plants.load(this.#about.plants, SUN);
    this.#scene.add(this.#plants.group);
    this.#changed = true;
  }

  /* Trees and bare buildings around the middle of the view; streets in detail, undergrowth, and buildings with
     their windows around the camera. A square of bare buildings hides those that stand there with their windows. */
  #loadSquares() {
    const { tile, block, masses, tiles, land, things, plants } = this.#about, { target } = this.#controls, { position } = this.#camera;
    const fromTarget = (east, north) => Math.hypot(east - target.x, north + target.z) - block * .7;
    const fromCamera = (east, north, size) => Math.hypot(Math.max(0, Math.abs(east - position.x) - size / 2), position.y, Math.max(0, Math.abs(north + position.z) - size / 2));
    for (const [name, east, north] of this.#land ? this.#middles(land.ground, block) : []) {
      const far = fromCamera(east, north, block);
      if (far < SHARP[0]) this.#loadSquare("ground", name, async () => (await this.#land.sharpen(name), true));
      else if (far > SHARP[1]) this.#forget("ground", name, () => this.#land.blur(name));
      if (far < SHARP[0] && name in things) this.#loadSquare("things", name, () => this.#stand(this.#loadModel(things[name]), east, north));
      if (!this.#plants) continue;
      for (const [kind, near, gone] of [["trees", fromTarget(east, north) < REACH, fromTarget(east, north) > REACH * 1.4], ["under", far < BUSHES[0], far > BUSHES[1]]]) {
        if (near && name in plants[kind]) this.#loadSquare(kind, name, async () => {
          this.#plants.sow(name, kind, await (await fetch(plants[kind][name])).arrayBuffer(), { east, north, size: block }, this.#land.heights);
          return true;
        });
        else if (gone) this.#forget(kind, name, () => this.#plants.clear(name, kind));
      }
    }
    for (const [name, east, north] of this.#middles(masses, block)) {
      if (fromTarget(east, north) < REACH) this.#loadSquare("masses", name, () => this.#stand(this.#loadMasses(masses[name]), east, north));
    }
    for (const [name, east, north] of this.#middles(tiles, tile)) {
      const far = fromCamera(east, north, tile), square = this.#squares.tiles.get(name);
      if (far < DETAIL * 1.15) this.#loadSquare("tiles", name, () => this.#stand(this.#loadModel(tiles[name]), east, north));
      if (!square?.model) continue;
      square.model.visible = far < DETAIL;
      if (far > FORGET) this.#forget("tiles", name, (model) => {
        this.#buildings.remove(model);
        model.traverse((o) => o.geometry?.dispose());
      });
    }
    for (const { model } of this.#squares.masses.values()) {
      if (model) for (const [name, number] of model.userData.tiles) model.setVisibleAt(number, !this.#squares.tiles.get(name)?.model?.visible);
    }
  }

  /* [name, east, north] of the middle of each square, in metres. */
  #middles(files, size) {
    if (!this.#grids.has(files)) this.#grids.set(files, Object.keys(files).map((name) => {
      const [column, row] = name.split("-").map(Number);
      return [name, this.#about.west + (column + .5) * size, this.#about.south + (row + .5) * size];
    }));
    return this.#grids.get(files);
  }

  #loadSquare(kind, name, load) {
    const squares = this.#squares[kind];
    if (squares.has(name)) return;
    const square = {};
    squares.set(name, square);
    load().then((model) => {
      square.model = model;
      this.#changed = true;
    }).catch(() => setTimeout(() => squares.delete(name), AGAIN));
  }

  async #stand(loading, east, north) {
    const model = await loading;
    model.position.set(east, 0, -north);
    this.#buildings.add(model);
    return model;
  }

  /* Gives the memory back. The file is still in the browser's cache. */
  #forget(kind, name, drop) {
    const square = this.#squares[kind].get(name);
    if (!square?.model) return;
    drop(square.model);
    this.#squares[kind].delete(name);
  }

  /* Each material of the file is one tile of buildings. All of them together are drawn in one go. */
  async #loadMasses(file) {
    const { scene } = await models.loadAsync(file), parts = [];
    scene.traverse((o) => o.isMesh && parts.push(o));
    const sum = (count) => parts.reduce((total, o) => total + count(o.geometry), 0);
    const all = new THREE.BatchedMesh(parts.length, sum((g) => g.attributes.position.count), sum((g) => g.index.count), MASSES);
    all.userData.tiles = parts.map((o) => {
      const { normal } = o.geometry.attributes;              // three bytes padded to four, which a batch would pack
      o.geometry.setAttribute("normal", new THREE.BufferAttribute(normal.data.array, 4, true));
      const number = all.addInstance(all.addGeometry(o.geometry));
      all.setMatrixAt(number, new THREE.Matrix4());
      return [o.material.name, number];
    });
    all.castShadow = all.receiveShadow = true;
    return all;
  }

  /* The simple model first. The detailed one is fetched and shown when the camera comes close. */
  #showLandmarks() {
    const { target } = this.#controls, { position } = this.#camera;
    for (const l of this.#landmarks) {
      const close = position.distanceTo(l.spot.position) < l.reach;
      if (Math.hypot(l.east - target.x, l.north + target.z) < REACH) this.#loadLevel(l, "far");
      if (close) this.#loadLevel(l, "near");
      const { near, far } = l.levels;
      if (near?.isObject3D) near.visible = close;
      if (far?.isObject3D) far.visible = !(close && near?.isObject3D);
    }
  }

  #loadLevel(landmark, level) {
    if (landmark.levels[level]) return;
    landmark.levels[level] = this.#loadModel(landmark[level]).then((model) => {
      landmark.spot.add(landmark.levels[level] = model);
      this.#changed = true;
    }).catch(() => setTimeout(() => delete landmark.levels[level], AGAIN));
  }

  async #loadModel(file) {
    const { scene } = await models.loadAsync(file), meshes = [];
    scene.traverse((o) => o.isMesh && meshes.push(o));
    await Promise.all(meshes.map(async (o) => {
      o.material = await this.#material(o.material.name);
      o.castShadow = !o.material.transparent;
      o.receiveShadow = true;
    }));
    return scene;
  }

  #material(name) {
    if (!this.#materials.has(name)) this.#materials.set(name, (async () => {
      const { kind, base, orm, normal } = this.#about.materials[name];
      const [map, mixed, normalMap] = await Promise.all([base, orm, normal].map((file) => this.#picture(file)));
      map.colorSpace = THREE.SRGBColorSpace;
      const m = new THREE.MeshStandardMaterial({ name, map, normalMap, aoMap: mixed, roughnessMap: mixed, metalnessMap: mixed, metalness: 1, vertexColors: true, shadowSide: THREE.DoubleSide });
      m.normalScale.y = -1;                                  // the pictures are not flipped
      if (kind === "stain") Object.assign(m, { transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1 });
      if (kind === "cutout") Object.assign(m, { alphaTest: .5, side: THREE.DoubleSide });
      return m;
    })());
    return this.#materials.get(name);
  }

  #picture(file) {
    if (!this.#materials.has(file)) this.#materials.set(file, pictures.loadAsync(file).then((t) => {
      t.flipY = false;                                       // as in glTF
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.anisotropy = 8;
      return t;
    }));
    return this.#materials.get(file);
  }
}

customElements.define("city-scene", CityScene);

/* <city-scene>: draws the city in 3D. The server's HTML inside it says what there is: the
   addresses of the files, and a link for every place that can be opened. It knows nothing
   about ownership or rules; tapping a place follows its link.

   start="east north width"      what to show first, in metres
   stats                         say how fast it draws, for development
   select(href)                  flies to a place; <map-focus> calls it
   look(east, north, distance, { up, turn })   puts the camera somewhere, angles in degrees

   Metres all the way: x is east, y is up and z is south of the map origin. */
import * as THREE from "three";
import { OrbitControls } from "../three/controls/OrbitControls.js";
import { GLTFLoader } from "../three/loaders/GLTFLoader.js";
import { HDRLoader } from "../three/loaders/HDRLoader.js";
import { mergeGeometries } from "../three/utils/BufferGeometryUtils.js";

const SUN = new THREE.Vector3(-.42, .52, .8).normalize();   // from the south-west, as in the photograph of the sky
const HAZE = 0xcfd8d8;
const REACH = 2200;                                          // squares this close to the middle of the view are loaded
const CLOSE = 4, CLOSEST = 240;                              // a landmark shows its details from this many times its size, or metres, away
const models = new GLTFLoader(), pictures = new THREE.TextureLoader();

export class CityScene extends HTMLElement {
  #about; #renderer; #camera; #controls; #scene; #sun; #resized; #listening; #flight; #signs = [];
  #tiles = new THREE.Group(); #landmarks = []; #asked = new Set(); #materials = new Map(); #changed = true;
  #frames = 0; #since = 0;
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
    this.#scene.background = new THREE.Color(HAZE);
    this.#scene.fog = new THREE.Fog(HAZE, 2000, 6500);
    this.#scene.add(this.#tiles);
    this.#sun = new THREE.DirectionalLight(0xffdcae, 4.2);
    this.#sun.castShadow = true;
    this.#sun.shadow.mapSize.set(2048, 2048);
    this.#scene.add(this.#sun, this.#sun.target);

    this.#camera = new THREE.PerspectiveCamera(35, 1, 2, 9000);
    this.#controls = new OrbitControls(this.#camera, canvas);
    Object.assign(this.#controls, { screenSpacePanning: false, minDistance: 25, maxDistance: 3500, maxPolarAngle: 1.5, enableDamping: true });
    this.#controls.mouseButtons = { LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.ROTATE };
    this.#controls.touches = { ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_ROTATE };
    this.#controls.addEventListener("start", () => this.#flight = null);

    this.#landmarks = this.#about.landmarks.map((l) => {
      const spot = new THREE.Group();
      spot.position.set(l.east, 0, -l.north);
      spot.rotation.y = THREE.MathUtils.degToRad(180 - l.faces);                 // unturned, the front looks south
      this.#scene.add(spot);
      return { ...l, spot, reach: Math.max(CLOSEST, l.radius * CLOSE), levels: {} };
    });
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
    this.#loadGround();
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
    this.look(east, north, width * 1.1);
  }

  look(east, north, distance, { up = 38, turn = 45 } = {}) {
    const a = THREE.MathUtils.degToRad(turn), b = THREE.MathUtils.degToRad(up);
    this.#controls.target.set(east, 0, -north);
    this.#camera.position.set(east - Math.sin(a) * Math.cos(b) * distance, Math.sin(b) * distance, -north + Math.cos(a) * Math.cos(b) * distance);
    this.#controls.update();
    this.#changed = true;
  }

  select(href) {
    const place = this.#signs.find(({ link }) => link.getAttribute("href") === href);
    for (const { link } of this.#signs) link.removeAttribute("aria-current");
    if (!place) return;
    place.link.setAttribute("aria-current", "page");
    const to = new THREE.Vector3(place.east, place.top * .4, -place.north), from = this.#camera.position.clone().sub(this.#controls.target);
    this.#flight = { to, away: from.setLength(Math.max(220, place.top * 3.2, place.radius * 4)).add(to) };
  }

  #zoom(factor) {
    const to = this.#controls.target.clone(), from = this.#camera.position.clone().sub(to);
    const { minDistance, maxDistance } = this.#controls;
    this.#flight = { to, away: from.setLength(THREE.MathUtils.clamp(from.length() / factor, minDistance, maxDistance)).add(to) };
  }

  #fly() {
    const { to, away } = this.#flight;
    const step = !this.#renderer.info.render.frame || matchMedia("(prefers-reduced-motion: reduce)").matches ? 1 : .09;   // opened at its own address: be there already
    this.#controls.target.lerp(to, step);
    this.#camera.position.lerp(away, step);
    if (this.#camera.position.distanceTo(away) < 1) this.#flight = null;
    this.#changed = true;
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
    const buttons = this.querySelector("#camera");
    buttons.hidden = false;
    buttons.addEventListener("click", (e) => {
      const zoom = e.target.closest("[data-zoom]")?.dataset.zoom;
      if (zoom === "reset") this.goHome(); else if (zoom) this.#zoom(+zoom);
    }, { signal });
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
    const [hit] = ray.intersectObjects([this.#tiles, ...this.#landmarks.map((l) => l.spot)]);
    if (!hit) return null;
    const far = (s) => Math.hypot(hit.point.x - s.east, hit.point.z + s.north);
    return this.#signs.filter((s) => far(s) < s.radius).sort((a, b) => far(a) - far(b))[0];
  }

  // --- drawing ------------------------------------------------------------------------------
  #frame(now) {
    if (this.#flight) this.#fly();
    if (!this.#controls.update() && !this.#changed) { this.#frames = 0; this.#since = now; return; }   // nothing moved
    this.#changed = false;
    this.#stayInside();
    this.#loadNearby();
    this.#showLandmarks();
    const { target } = this.#controls, reach = THREE.MathUtils.clamp(this.#camera.position.distanceTo(target) * 1.1, 80, 1500);
    Object.assign(this.#sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: 1, far: reach * 4 });
    this.#sun.shadow.camera.updateProjectionMatrix();
    this.#sun.shadow.normalBias = reach / 1500;
    this.#sun.target.position.copy(target);
    this.#sun.position.copy(SUN).multiplyScalar(reach * 2).add(target);
    this.#renderer.info.reset();
    this.#renderer.render(this.#scene, this.#camera);
    this.#placeSigns();
    this.#count(now);
  }

  #count(now) {
    this.#frames++;
    if (now - this.#since < 500) return;
    const { calls, triangles } = this.#renderer.info.render, fps = Math.round(this.#frames * 1000 / (now - this.#since));
    this.stats = { fps, calls, triangles, tiles: this.#tiles.children.length, asked: this.#asked.size };
    if (this.hasAttribute("stats")) this.querySelector("#readout").textContent = `${this.#about.buildings} buildings, ${fps} frames a second, ${(triangles / 1e6).toFixed(1)} million triangles`;
    this.#frames = 0;
    this.#since = now;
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

  /* The ground comes in flat layers, lowest first, each named after a colour of the map. They
     are painted over each other in that order before anything else, which needs no depth. */
  async #loadGround() {
    const { scene } = await models.loadAsync(this.#about.ground);
    const css = getComputedStyle(this), flat = [], standing = [];
    scene.traverse((o) => {
      if (!o.isMesh) return;
      const name = o.material.name.replace(/^\d+-/, ""), colour = new THREE.Color(css.getPropertyValue(`--map-${name}`).trim() || "#6b5138");
      const { position, normal } = o.geometry.attributes, shape = new THREE.BufferGeometry().setIndex(o.geometry.index).setAttribute("position", position).setAttribute("normal", normal);
      const colours = new Float32Array(position.count * 3);
      for (let i = 0; i < colours.length; i += 3) colour.toArray(colours, i);
      shape.setAttribute("color", new THREE.BufferAttribute(colours, 3));
      (name === o.material.name ? standing : flat).push(shape);
    });
    const look = { vertexColors: true, roughness: .95 };
    const ground = new THREE.Mesh(mergeGeometries(flat), new THREE.MeshStandardMaterial({ ...look, color: new THREE.Color(1.1, 1.16, 1.04), depthTest: false, depthWrite: false }));
    const trees = new THREE.Mesh(mergeGeometries(standing), new THREE.MeshStandardMaterial(look));
    ground.renderOrder = -1;
    ground.receiveShadow = trees.receiveShadow = trees.castShadow = true;
    this.#scene.add(ground, trees);
    this.#changed = true;
  }

  #loadNearby() {
    const { tile, west, south, tiles } = this.#about, { target } = this.#controls;
    for (const [name, file] of Object.entries(tiles)) {
      if (this.#asked.has(name)) continue;
      const [column, row] = name.split("-").map(Number), east = west + (column + .5) * tile, north = south + (row + .5) * tile;
      if (Math.hypot(east - target.x, north + target.z) > REACH) continue;
      this.#asked.add(name);
      this.#loadTile(file, east, north).catch(() => this.#asked.delete(name));      // tried again when the view moves
    }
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
    }).catch(() => delete landmark.levels[level]);           // tried again when the view moves
  }

  async #loadTile(file, east, north) {
    const model = await this.#loadModel(file);
    model.position.set(east, 0, -north);
    this.#tiles.add(model);
    this.#changed = true;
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

// Every element that buildings are made of, by itself: kit parts, mouldings, and surfaces.
// It reads what baking wrote to library/, so it is never out of date.
// Address options: ?show=window-sash&level=far&mode=shape&light=-60&lines=on
import * as THREE from 'three';
import { OrbitControls } from 'three/controls/OrbitControls.js';
import { props } from './props.js';
import { aimSun, makeRenderer, makeScene, material, rules } from './scene.js';

const PLURAL = { window: 'Windows', door: 'Doors', shop: 'Shopfronts', column: 'Columns', ornament: 'Ornaments' };
const colours = { walls: '#f2ead8', trim: '#f7f4ec', joinery: '#2f5a4a', roof: '#ffffff' };        // the slots a building fills in
const [{ parts, trims }, { surfaces, stains }] = await Promise.all([fetch('library/kit.json').then((r) => r.json()), rules]);

// --- what there is: {name: {group, about, levels: {near: pieces, mid?: pieces, far: pieces}}} ----------
// A piece is {material, slot, at, normal, uv, index, fade?}, in building space: x right, y inwards, z up.
// Street things come as finished shapes: {material, shape}.
function quad(material, slot, corners, uv, fade) {
  const [a, b, c] = corners.map((p) => new THREE.Vector3(...p));
  const normal = b.sub(a).cross(c.sub(a)).normalize().toArray();
  return { material, slot, at: corners, normal: corners.map(() => normal), uv, index: [0, 1, 2, 0, 2, 3], fade };
}

const partPieces = (faces) => Object.entries(faces).map(([slot, f]) => ({ material: 'kit', slot, ...f }));

// A length of moulding, with its ends closed.
function trimPieces({ profile, v, slot, long, see_through: open }, keep) {
  const name = open ? 'trim-open' : 'trim', at = (x, j) => [x, -profile[j][0], profile[j][1]], out = [];
  const half = Math.min(1, Math.max(.4, ...profile.flat().map((c) => c * 1.7)));
  for (let i = 1; i < keep.length; i++) {
    const [j, k] = [keep[i - 1], keep[i]];
    out.push(quad(name, slot, [at(-half, j), at(half, j), at(half, k), at(-half, k)], [[0, v[j]], [2 * half / long, v[j]], [2 * half / long, v[k]], [0, v[k]]]));
  }
  const ring = keep.filter((j, i) => !i || String(profile[j]) !== String(profile[keep[0]]));
  if (ring.length > 2) {
    const cut = THREE.ShapeUtils.triangulateShape(ring.map((j) => new THREE.Vector2(...profile[j])), []);
    for (const e of [-1, 1]) for (const [a, b, c] of cut) {
      const [p, q, r] = [a, b, c].map((i) => profile[ring[i]]), left = (q[0] - p[0]) * (r[1] - p[1]) > (q[1] - p[1]) * (r[0] - p[0]);
      const corners = (left === e < 0 ? [a, b, c] : [a, c, b]).map((i) => ring[i]);
      out.push({ material: name, slot, at: corners.map((j) => at(e * half, j)), normal: corners.map(() => [e, 0, 0]), uv: corners.map((j) => [.1 + profile[j][0] / 4, (v[0] + v.at(-1)) / 2]), index: [0, 1, 2] });
    }
  }
  return out;
}

// A piece of wall, roof or floor, three metres square; stains lie on plaster.
function surfacePieces(name) {
  const lean = name.startsWith('floor-') ? 0 : name.startsWith('roof-') ? Math.PI / 6 : Math.PI / 2;
  const sheet = (name, slot, z0, z1, uv, fade, t = 0) => quad(name, slot, [[-1.5, z0], [1.5, z0], [1.5, z1], [-1.5, z1]].map(([x, s]) => [x, s * Math.cos(lean) - t, s * Math.sin(lean)]), uv, fade);
  const tiled = (size) => [[0, 0], [3 / size, 0], [3 / size, 3 / size], [0, 3 / size]];
  if (surfaces[name]) return [sheet(name, lean < 1 && lean ? 'roof' : name.startsWith('plaster') ? 'walls' : 'plain', 0, 3, tiled(surfaces[name].size))];
  const wide = name === 'plaster-fallen' ? 1 : 3 / stains[name].size, whole = [[0, 0], [wide, 0], [wide, 1], [0, 1]];
  const [z0, z1, fade] = { 'stain-run': [1, 3, [0, 0, 1, 1]], 'stain-damp': [0, 1.8, [1, 1, 0, 0]] }[name] ?? [0, 3];
  return [sheet('plaster', 'walls', 0, 3, tiled(surfaces.plaster.size)), sheet(name, 'plain', z0, z1, whole, fade, .012)];
}

const items = {};
for (const [name, p] of Object.entries(parts)) items[name] = { group: PLURAL[p.kind], about: p.about, levels: { near: partPieces(p.low), ...(p.card && name !== 'vent' && { far: partPieces(p.card) }) } };      // the ventilator is simple as it is
for (const [name, t] of Object.entries(trims)) items[name] = { group: t.see_through ? 'Railings and fretwork' : 'Mouldings', about: t.about, repeats: t.long, levels: { near: trimPieces(t, t.profile.map((_, j) => j)), far: trimPieces(t, t.far) } };
for (const [name, s] of Object.entries({ ...surfaces, ...stains })) items[name] = { group: name in stains ? 'Stains' : 'Surfaces', about: s.use[0].toUpperCase() + s.use.slice(1) + '.', repeats: s.size, levels: { near: surfacePieces(name) } };
const things = await props;
for (const [name, p] of Object.entries(things)) items[name] = { group: 'Street things', about: p.about, original: p.original, levels: Object.fromEntries(['near', 'mid', 'far'].map((l) => [l, [p.levels[l]]])) };
const names = Object.keys(items).sort((a, b) => order(a) - order(b));
function order(name) { return [...Object.values(PLURAL), 'Railings and fretwork', 'Mouldings', 'Street things', 'Surfaces', 'Stains'].indexOf(items[name].group); }

// --- making one -------------------------------------------------------------------------------------
const clay = new THREE.MeshStandardMaterial({ color: 0xb9b2a6, roughness: .9, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
const ink = new THREE.LineBasicMaterial({ color: 0x1c4f8a });
const alone = new Map();                                   // single maps, shown as they are
const MAPS = { colour: ['map', 'rgb'], normal: ['normalMap', 'rgb'], rough: ['roughnessMap', 'ggg'], shade: ['aoMap', 'rrr'] };

async function dress(name, mode) {
  const real = await material(name);
  if (mode === 'shape') return clay;
  if (mode === 'finished') return real;
  const key = `${name} ${mode}`, [map, part] = MAPS[mode];
  if (!alone.has(key)) {
    const m = new THREE.MeshBasicMaterial({ map: real[map], toneMapped: false, side: THREE.DoubleSide });
    m.onBeforeCompile = (shader) => { shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', `diffuseColor.rgb = pow(texture2D(map, vMapUv).${part}, vec3(${mode === 'colour' ? '1.' : '2.2'}));`); };
    m.customProgramCacheKey = () => mode;
    alone.set(key, m);
  }
  return alone.get(key);
}

async function make(name, { level = 'near', mode = 'finished', lines = false } = {}) {
  const model = new THREE.Group(), turn = ([x, y, z]) => [x, z, -y];
  for (const p of items[name].levels[level] ?? items[name].levels.near) {
    if (mode === 'shape' && name in stains && p.material === name) continue;       // a stain has no shape
    const shape = p.shape?.clone() ?? new THREE.BufferGeometry(), c = new THREE.Color(colours[p.slot] ?? '#ffffff');
    const set = (key, rows, size) => shape.setAttribute(key, new THREE.Float32BufferAttribute(rows.flat(), size));
    if (!p.shape) {
      set('position', p.at.map(turn), 3);
      set('normal', p.normal.map(turn), 3);
      set('uv', p.uv.map(([u, v]) => [u, 1 - v]), 2);
      set('color', p.at.map((_, i) => [c.r, c.g, c.b, p.fade?.[i] ?? 1]), 4);
      shape.setIndex(p.index);
    }
    const mesh = new THREE.Mesh(shape, await dress(p.material, mode));
    mesh.castShadow = !(p.material in stains);
    mesh.receiveShadow = true;
    model.add(mesh);
    if (lines) model.add(new THREE.LineSegments(new THREE.WireframeGeometry(shape), ink));
  }
  return model;
}
const triangles = (pieces) => pieces.reduce((sum, p) => sum + (p.shape ? p.shape.index.count : p.index.length) / 3, 0);

// --- the stage ----------------------------------------------------------------------------------------
const dialog = document.querySelector('#show'), form = dialog.querySelector('form'), canvas = dialog.querySelector('canvas');
const renderer = makeRenderer(canvas), { scene, sun } = makeScene(renderer, false), camera = new THREE.PerspectiveCamera(26, 1, .05, 200);
scene.background = new THREE.Color('#dcd8ce');
const floor = new THREE.Group().add(new THREE.Mesh(new THREE.CircleGeometry(12, 48).rotateX(-Math.PI / 2), new THREE.ShadowMaterial({ opacity: .22 })), new THREE.GridHelper(12, 12, 0xa9a294, 0xc4beb1));
floor.children[0].receiveShadow = true;
floor.children[1].position.y = -.004;
scene.add(floor);
let model, seen;

// Put a model on the stage, the camera where all of it is just in the picture.
function stage(next, name, keepCamera) {
  if (model) scene.remove(model);
  model?.traverse((o) => o.geometry?.dispose());
  scene.add(model = next);
  if (keepCamera) return light();
  const box = seen = new THREE.Box3().setFromObject(model), middle = box.getCenter(new THREE.Vector3());
  const long = name in trims, below = name === 'eaves', from = new THREE.Vector3(long ? .75 : -.45, below ? -.6 : long ? .45 : name.startsWith('floor-') ? 1 : .28, 1).normalize();
  const right = new THREE.Vector3(0, 1, 0).cross(from).normalize(), up = from.clone().cross(right), slope = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  let away = 0;
  for (const x of [box.min.x, box.max.x]) for (const y of [box.min.y, box.max.y]) for (const z of [box.min.z, box.max.z]) {
    const p = new THREE.Vector3(x, y, z).sub(middle);
    away = Math.max(away, p.dot(from) + 1.12 * Math.max(Math.abs(p.dot(right)) / camera.aspect, Math.abs(p.dot(up))) / slope);
  }
  camera.position.copy(middle).addScaledVector(from, away);
  camera.lookAt(middle);
  floor.position.y = box.min.y - .002;
  floor.visible = !below;
  light();
}
function light() {
  const middle = seen.getCenter(new THREE.Vector3());
  aimSun(sun, seen.getSize(new THREE.Vector3()).length() * .8, middle.x, middle.z, THREE.MathUtils.degToRad(+form.elements.light.value + 27.7));       // the sun stands 27.7 degrees to the left
}

// --- the wall of pictures -----------------------------------------------------------------------------
const gallery = document.querySelector('#gallery'), waiting = [];
gallery.innerHTML = `<header><h1>Parts gallery</h1><p>${names.length} elements. Pick one to turn it around, see its triangles, or change its colours.</p><a href="./">Buildings</a></header>`;
for (const group of new Set(names.map((n) => items[n].group))) {
  const section = document.createElement('section'), title = document.createElement('h2');
  title.textContent = group;
  section.append(title);
  for (const name of names.filter((n) => items[n].group === group)) {
    const card = document.createElement('button'), picture = new Image(320, 320);
    picture.alt = '';
    card.append(picture, name);
    card.value = name;
    section.append(card);
    waiting.push([name, picture]);
  }
  gallery.append(section);
}
scene.remove(floor);                                       // only for the large picture
renderer.setSize(320, 320, false);
for (const [name, picture] of waiting) {
  stage(await make(name), name);
  renderer.render(scene, camera);
  picture.src = canvas.toDataURL('image/webp', .9);
}
scene.add(floor);
window.stats = { elements: names.length };

// --- one by itself --------------------------------------------------------------------------------------
const controls = new OrbitControls(camera, canvas);
let now;
const fit = () => {
  const { clientWidth: w, clientHeight: h } = canvas;
  if (canvas.width === Math.floor(w * renderer.getPixelRatio()) && canvas.height === Math.floor(h * renderer.getPixelRatio())) return;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
};

async function open(name, keepCamera = false) {
  const item = items[name], field = form.elements;
  now = name;
  field.level.disabled = !item.levels.far;
  field.level.namedItem('mid').hidden = !item.levels.mid;
  const level = !item.levels.far ? 'near' : item.levels[field.level.value] ? field.level.value : 'far', next = await make(name, { level, mode: field.mode.value, lines: field.lines.checked });
  if (now !== name) return;                                // another was picked meanwhile
  if (!dialog.open) dialog.showModal();
  fit();
  stage(next, name, keepCamera);
  if (!keepCamera) {
    controls.target.copy(seen.getCenter(new THREE.Vector3()));
    controls.minDistance = .3;
    controls.maxDistance = 25;
  }
  // Things on a wall have no back, and neither have flat pictures.
  const span = (axis) => { const all = item.levels.near.flatMap((p) => (p.at ?? things[name].corners).map((q) => q[axis])); return [Math.min(...all), Math.max(...all)]; }, metres = (axis) => (span(axis)[1] - span(axis)[0]).toFixed(2);
  const free = things[name] ? true : trims[name] ? !trims[name].wall : parts[name] && !parts[name].opening && level === 'near' && span(1)[1] > .15;
  controls.maxAzimuthAngle = free ? Infinity : 1.2;
  controls.minAzimuthAngle = -controls.maxAzimuthAngle;
  controls.update();
  const measure = parts[name] || things[name] ? `${metres(0)} × ${metres(2)} × ${metres(1)} m` : trims[name] ? `${metres(2)} m high, ${metres(1)} m deep; repeats every ${item.repeats} m` : `the picture covers ${item.repeats} m`;
  const count = Object.entries(item.levels).map(([l, pieces]) => `${triangles(pieces)} ${l}`).join(', ') + (item.original ? `; the original had ${item.original.toLocaleString('en')}` : '');
  document.querySelector('#name').textContent = name;
  document.querySelector('#about').textContent = item.about;
  document.querySelector('#facts').innerHTML = `<dt>Size</dt><dd>${measure}</dd>${name in surfaces || name in stains ? '' : `<dt>Triangles</dt><dd>${count}</dd>`}<dt>Grid</dt><dd>1 m</dd>`;
  const slots = new Set(item.levels.near.map((p) => p.slot));
  for (const label of document.querySelectorAll('#colours label')) label.hidden = !slots.has(label.firstElementChild.name);
  document.querySelector('#colours').hidden = field.mode.value !== 'finished' || !Object.keys(colours).some((s) => slots.has(s));
  const asked = new URLSearchParams({ show: name, level, mode: field.mode.value, light: field.light.value, ...(field.lines.checked && { lines: 'on' }) });
  history.replaceState(null, '', `?${asked}`);
  renderer.setAnimationLoop(() => { fit(); controls.update(); renderer.render(scene, camera); });
}
const step = (by) => open(names[(names.indexOf(now) + by + names.length) % names.length]);

for (const [slot, colour] of Object.entries(colours)) {
  const label = document.createElement('label');
  label.innerHTML = `${slot} <input type="color" name="${slot}" value="${colour}">`;
  label.prepend(label.lastElementChild);
  document.querySelector('#colours').append(label);
}
form.addEventListener('input', ({ target }) => {
  if (target.name === 'light') return light();
  if (target.name in colours) colours[target.name] = target.value;
  open(now, true);
});
gallery.addEventListener('click', ({ target }) => target.closest('button') && open(target.closest('button').value));
form.addEventListener('click', ({ target }) => target.name === 'step' && step(+target.value));
dialog.addEventListener('keydown', (e) => {
  if (e.target.matches('select, input') || !['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
  e.preventDefault();
  step(e.key === 'ArrowLeft' ? -1 : 1);
});
dialog.addEventListener('close', () => {
  renderer.setAnimationLoop(null);
  history.replaceState(null, '', location.pathname);
});

const asked = new URLSearchParams(location.search);
for (const key of ['level', 'mode', 'light']) if (asked.has(key)) form.elements[key].value = asked.get(key);
form.elements.lines.checked = asked.has('lines');
if (items[asked.get('show')]) open(asked.get('show'));

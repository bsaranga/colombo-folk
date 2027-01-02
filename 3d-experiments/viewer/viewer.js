// Shows buildings as the game would: shared textures, and detail by distance.
// Run python3 serve.py and open http://localhost:8770.
// Address options: ?building=old-town-hall&level=near&copies=30&view=corner&things=on
import * as THREE from 'three';
import { OrbitControls } from 'three/controls/OrbitControls.js';
import { scatter } from './props.js';
import { aimSun, listBuildings, loadBuilding, makeRenderer, makeScene, memory, place } from './scene.js';

const buildings = await listBuildings();
const panel = document.querySelector('#panel'), numbers = document.querySelector('#numbers');
const asked = new URLSearchParams(location.search);
const chosen = buildings[asked.get('building')] ? asked.get('building') : Object.keys(buildings)[0];
if (!chosen) {
  numbers.value = 'No buildings yet. Make some: python3 generate.py build recipes/*.json';
  throw new Error(numbers.value);
}
const { plot: [w, d], views, levels, file } = buildings[chosen];
panel.building.append(...Object.keys(buildings).map((name) => new Option(name)));
panel.view.append(...Object.keys(views).map((name) => new Option(name)));
panel.level.append(new Option('by distance', 'auto'), ...Object.keys(levels).map((name) => new Option(name)));
panel.building.value = chosen;
for (const name of ['level', 'copies', 'view']) if (asked.has(name)) panel[name].value = asked.get(name);
panel.things.checked = asked.has('things');
for (const name of ['level', 'view']) if (panel[name].selectedIndex < 0) panel[name].selectedIndex = 0;

const renderer = makeRenderer(document.querySelector('#view'));
const { scene, sun } = makeScene(renderer);
const camera = new THREE.PerspectiveCamera(40, 1, .5, 3000);
const controls = new OrbitControls(camera, renderer.domElement);
controls.maxPolarAngle = Math.PI / 2 - .01;

const started = performance.now();
const models = Object.fromEntries(await Promise.all(Object.keys(levels).map(async (level) => [level, await loadBuilding(file(level))])));
const loadTime = performance.now() - started;
const street = new THREE.Group(), flags = [];
scene.add(street);

// Some life along the front of a building: [name, metres from the middle as part of its width, metres before the front, turn, scale].
const SET = [
  ['lamp-post', -.62, 3.2], ['lamp-post', .62, 3.2], ['bench', -.34, 2.6], ['bench', .34, 2.6], ['cart', .1, 7.5, .25], ['cask', -.52, 1.4], ['cask', -.56, 2.2, 1], ['cask', -.6, 1.3, 2],
  ['crate', .5, 1.5, .3], ['crate', .53, 2.1, -.4], ['chest', .47, 2.2, .6], ['sacks', .57, 1.5, .5], ['sacks', -.47, 2.1, 2.2], ['rope', .5, 2.8], ['basket', .44, 1.5], ['jar', -.47, 1.4], ['jar', -.44, 1.7, 1],
  ['banana', -.2, 1.2, 0, 1.4], ['palm', .2, 1.2, 1, 1.4], ['palm', -.24, 1.1, 2, 1.2], ['banana', .24, 1.1, 2, 1.2], ['gate', -.95, 0], ['gate', .95, 0], ['fountain', -.95, 9], ['cannon', .95, 9],
];
let things, version = 0;
async function furnish(spots) {
  const mine = ++version, next = spots.length ? await scatter(spots) : null;
  if (mine !== version) return;                            // changed again meanwhile
  if (things) { scene.remove(things.group); things.dispose(); }
  if (things = next) scene.add(things.group);
}

function wave(model) {
  for (const clip of model.animations) {
    flags.push(new THREE.AnimationMixer(model));
    flags.at(-1).clipAction(clip).play();
  }
  return model;
}

function fill() {
  street.clear();
  flags.length = 0;
  const spots = [];
  const count = Math.max(1, Math.min(100, +panel.copies.value || 1)), across = Math.ceil(Math.sqrt(count));
  for (let i = 0; i < count; i++) {
    const lod = new THREE.LOD();
    for (const [level, from] of Object.entries(levels)) {
      if (panel.level.value === 'auto') lod.addLevel(wave(models[level].clone()), from, .05);
      else if (panel.level.value === level) lod.addLevel(wave(models[level].clone()), 0);
    }
    lod.position.set((i % across - (across - 1) / 2) * (w + 14), 0, -Math.floor(i / across) * (d + 14));
    street.add(lod);
    if (panel.things.checked) for (const [name, x, y, turn, scale] of SET) spots.push({ name, at: [lod.position.x + x * w, 0, lod.position.z + d / 2 + y], turn, scale });
  }
  furnish(spots);
  aimSun(sun, Math.max(w, d) * (.9 + .75 * (across - 1)), 0, -(across - 1) * (d + 14) / 2);
}
function look() {
  controls.target.copy(place(camera, views[panel.view.value]));
  controls.update();
}
panel.addEventListener('submit', (e) => e.preventDefault());
panel.addEventListener('change', ({ target }) => {
  const next = new URLSearchParams(new FormData(panel));
  if (target.name === 'building') { next.delete('view'); location.search = next; return; }
  history.replaceState(null, '', `?${next}`);
  target.name === 'view' ? look() : fill();
});
fill();
look();

let frames = 0, since = performance.now();
renderer.setAnimationLoop((now) => {
  const { clientWidth: across, clientHeight: down } = renderer.domElement;
  if (renderer.domElement.width !== Math.floor(across * renderer.getPixelRatio()) || renderer.domElement.height !== Math.floor(down * renderer.getPixelRatio())) {
    renderer.setSize(across, down, false);
    camera.aspect = across / down;
    camera.updateProjectionMatrix();
  }
  controls.update();
  for (const flag of flags) flag.setTime(now / 1000);      // all in step, so that a change of level does not show
  things?.update(camera, panel.level.value === 'auto' ? undefined : panel.level.value);
  renderer.info.reset();
  renderer.render(scene, camera);
  frames++;
  if (now - since > 500) {
    const { calls, triangles } = renderer.info.render;
    window.stats = { fps: Math.round(frames * 1000 / (now - since)), calls, triangles, textureMB: Math.round(memory.textures / 1e6), loadMs: Math.round(loadTime), ...(things && { things: things.count() }) };
    numbers.value = `${stats.fps} frames a second\n${triangles.toLocaleString('en')} triangles with shadows\n${calls} draw calls\n${stats.textureMB} MB of textures unpacked${things ? `\nStreet things: ${Object.entries(stats.things).map(([level, n]) => `${n} ${level}`).join(', ')}` : ''}`;
    frames = 0;
    since = now;
  }
});

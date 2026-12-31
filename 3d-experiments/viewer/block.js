// Every generated building that has a place on the map, standing there.
// Address options: ?match=pettah, &level=near or far, &from=x,y,z in metres (x east, y north, z up)
import * as THREE from 'three';
import { OrbitControls } from 'three/controls/OrbitControls.js';
import { aimSun, listBuildings, loadBuilding, makeRenderer, makeScene, memory } from './scene.js';

const asked = new URLSearchParams(location.search), numbers = document.querySelector('#numbers');
const here = Object.entries(await listBuildings()).filter(([name, b]) => b.place && name.includes(asked.get('match') ?? ''));
if (!here.length) numbers.value = 'No building has a place yet. Make some: python3 generate.py outline osm --within …';

const renderer = makeRenderer(document.querySelector('#view'));
const { scene, sun } = makeScene(renderer), camera = new THREE.PerspectiveCamera(40, 1, 1, 3000);
const controls = new OrbitControls(camera, renderer.domElement);
controls.maxPolarAngle = Math.PI / 2 - .01;

// Metres from the middle of the block: x east, z south.
const mean = (key) => here.reduce((sum, [, b]) => sum + b.place[key], 0) / here.length;
const lat = mean('lat'), lon = mean('lon'), east = 111320 * Math.cos(THREE.MathUtils.degToRad(lat)), north = 110590;
let reach = 20;
await Promise.all(here.map(async ([, b]) => {
  const spot = new THREE.LOD();
  for (const [level, from] of Object.entries(b.levels)) if (!asked.has('level') || asked.get('level') === level) spot.addLevel(await loadBuilding(b.file(level)), asked.has('level') ? 0 : from, .05);
  spot.position.set((b.place.lon - lon) * east, 0, (lat - b.place.lat) * north);
  spot.rotation.y = THREE.MathUtils.degToRad(180 - b.place.bearing);         // unturned, a model faces south
  reach = Math.max(reach, spot.position.length() + 20);
  scene.add(spot);
}));
aimSun(sun, reach);
const [x, y, z] = asked.get('from')?.split(',').map(Number) ?? [-reach * .8, -reach * 1.1, reach * .7];
camera.position.set(x, z, -y);
controls.update();

let frames = 0, since = performance.now();
renderer.setAnimationLoop((now) => {
  const { clientWidth: across, clientHeight: down } = renderer.domElement, ratio = renderer.getPixelRatio();
  if (renderer.domElement.width !== Math.floor(across * ratio) || renderer.domElement.height !== Math.floor(down * ratio)) {
    renderer.setSize(across, down, false);
    camera.aspect = across / down;
    camera.updateProjectionMatrix();
  }
  controls.update();
  renderer.info.reset();
  renderer.render(scene, camera);
  frames++;
  if (now - since > 500) {
    const { calls, triangles } = renderer.info.render;
    window.stats = { buildings: here.length, fps: Math.round(frames * 1000 / (now - since)), calls, triangles, textureMB: Math.round(memory.textures / 1e6) };
    if (here.length) numbers.value = `${here.length} buildings, ${stats.fps} frames a second\n${triangles.toLocaleString('en')} triangles with shadows, ${calls} draw calls`;
    frames = 0;
    since = now;
  }
});

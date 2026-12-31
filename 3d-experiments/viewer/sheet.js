// Every generated building side by side, to compare seeds and settings.
// Address options: ?names=shop-1,shop-2 or ?match=shop, &view=corner, &level=near, &across=5
import * as THREE from 'three';
import { aimSun, listBuildings, loadBuilding, makeRenderer, makeScene, place } from './scene.js';

const asked = new URLSearchParams(location.search), sheet = document.querySelector('#sheet');
const buildings = await listBuildings();
const names = asked.get('names')?.split(',') ?? Object.keys(buildings).filter((n) => n.includes(asked.get('match') ?? ''));
const view = asked.get('view') ?? 'corner', level = asked.get('level') ?? 'near';
sheet.style.setProperty('--across', asked.get('across') ?? 5);

const renderer = makeRenderer(document.createElement('canvas'));
const { scene, sun } = makeScene(renderer), camera = new THREE.PerspectiveCamera(40, 4 / 3, .5, 3000);
renderer.setSize(720, 540, false);
for (const name of names) {
  const b = buildings[name], model = await loadBuilding(b.file(level));
  scene.add(model);
  aimSun(sun, Math.max(...b.plot, b.top) * .9);
  place(camera, b.views[view]);
  renderer.render(scene, camera);
  scene.remove(model);
  const card = document.createElement('a'), picture = new Image();
  card.href = `./?building=${name}`;
  picture.src = renderer.domElement.toDataURL('image/webp', .9);
  card.append(picture, `${name}: ${b.about}, ${b.triangles[level].toLocaleString('en')} triangles`);
  sheet.append(card);
}
window.stats = { buildings: names.length };

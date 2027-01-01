// Street things: lamps, carts, casks, plants. Each comes in three versions, for near, middle and far.
// All of them are drawn in two calls (solid things, and cut-outs), however many there are.
import * as THREE from 'three';
import { GLTFLoader } from 'three/loaders/GLTFLoader.js';
import { material } from './scene.js';

// From how far away each version is used, in times the thing's own size: a cart changes later than a jar.
export const LEVELS = { near: 0, mid: 9, far: 50 };
const GONE = 130;                                          // by then it is a few pixels high

// {name: {about, size, original, levels: {near: {shape, material}, mid, far}}}
export const props = new GLTFLoader().loadAsync('library/props.glb').then(({ scene }) => {
  const found = {};
  for (const { name, geometry: shape, material: { name: material }, userData: { about, size, original } } of scene.children) {
    const [, thing, level] = name.match(/^(.*)-(\w+)$/);
    (found[thing] ??= { about, size, original, levels: {} }).levels[level] = { shape, material };
    if (level === 'near') { shape.computeBoundingBox(); found[thing].corners = [shape.boundingBox.min, shape.boundingBox.max].map(({ x, y, z }) => [x, -z, y]); }
  }
  return found;
});

// spots: [{name, at: [x, y, z], turn (radians), scale}]. Add `group` to the scene, and call `update` before every picture.
export async function scatter(spots) {
  const all = await props, group = new THREE.Group(), batches = {};
  const kinds = [...new Set(spots.map((s) => s.name))].flatMap((name) => Object.values(all[name].levels));
  for (const name of new Set(kinds.map((k) => k.material))) {
    const shapes = kinds.filter((k) => k.material === name).map((k) => k.shape), sum = (count) => shapes.reduce((n, s) => n + count(s), 0);
    const mesh = batches[name] = new THREE.BatchedMesh(spots.length, sum((s) => s.attributes.position.count), sum((s) => s.index.count), await material(name));
    mesh.ids = new Map(shapes.map((s) => [s, mesh.addGeometry(s)]));
    mesh.castShadow = mesh.receiveShadow = true;
    group.add(mesh);
  }
  const place = new THREE.Object3D(), things = spots.map(({ name, at, turn = 0, scale = 1 }) => {
    const { size, levels } = all[name], reach = size * scale;
    place.position.set(...at);
    place.rotation.y = turn;
    place.scale.setScalar(scale);
    place.updateMatrix();
    const slot = {};
    for (const [level, { shape, material }] of Object.entries(levels)) {
      const mesh = batches[material];
      if (!(material in slot)) {
        mesh.setMatrixAt(slot[material] = mesh.addInstance(mesh.ids.get(shape)), place.matrix);
        mesh.setVisibleAt(slot[material], false);
      }
    }
    return { levels, slot, reach, at: place.position.clone(), shown: null };
  });

  const eye = new THREE.Vector3(), order = Object.entries(LEVELS).reverse();
  // `only`: show this version, whatever the distance.
  function update(camera, only) {
    camera.getWorldPosition(eye);
    const zoom = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) / .364;          // as seen through a 40 degree lens
    for (const t of things) {
      const far = eye.distanceTo(t.at) * zoom / t.reach;
      const level = only ?? (far > GONE ? undefined : order.find(([name, from]) => far >= from * (name === t.shown ? .92 : 1))[0]);      // slow to change back, so that nothing flickers
      if (level === t.shown) continue;
      if (t.shown) { const { material } = t.levels[t.shown]; batches[material].setVisibleAt(t.slot[material], false); }
      if (level) {
        const { material, shape } = t.levels[level], mesh = batches[material];
        mesh.setGeometryIdAt(t.slot[material], mesh.ids.get(shape));
        mesh.setVisibleAt(t.slot[material], true);
      }
      t.shown = level;
    }
  }
  return { group, update, dispose: () => Object.values(batches).forEach((mesh) => mesh.dispose()), count: () => things.reduce((n, { shown }) => ({ ...n, [shown ?? 'gone']: (n[shown ?? 'gone'] ?? 0) + 1 }), {}) };
}

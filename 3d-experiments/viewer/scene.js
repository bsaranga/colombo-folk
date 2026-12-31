// What every page here shares: the light of the game, the shared materials, and loading a building.
import * as THREE from 'three';
import { GLTFLoader } from 'three/loaders/GLTFLoader.js';

export function makeRenderer(canvas) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = 1.3;
  renderer.shadowMap.enabled = true;
  renderer.info.autoReset = false;                         // count the shadow pass too
  return renderer;
}

// --- light: a sky painted on a ball, which also lights the shade, and a sun -------------------
function skyBall() {
  const ball = new THREE.SphereGeometry(1500, 32, 24), colours = [], at = ball.attributes.position;
  const ground = new THREE.Color(0x8a7c5e), low = new THREE.Color(0xdad9d0), high = new THREE.Color(0x6d93b5);
  for (let i = 0; i < at.count; i++) {
    const h = at.getY(i) / 1500;
    const c = h < 0 ? low.clone().lerp(ground, Math.min(1, -h * 12)) : low.clone().lerp(high, Math.pow(h, .55));
    colours.push(c.r, c.g, c.b);
  }
  ball.setAttribute('color', new THREE.Float32BufferAttribute(colours, 3));
  return new THREE.Mesh(ball, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide, toneMapped: false, depthWrite: false }));
}
export function makeScene(renderer) {
  const scene = new THREE.Scene();
  const sky = skyBall();
  const only = new THREE.Scene().add(sky.clone());
  scene.environment = new THREE.PMREMGenerator(renderer).fromScene(only, 0, 1, 2000).texture;
  scene.environmentIntensity = .7;
  scene.add(sky);
  const sun = new THREE.DirectionalLight(0xffdcae, 4.2);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.normalBias = .06;
  sun.shadow.bias = -.0003;
  scene.add(sun, sun.target);
  const lawn = new THREE.Mesh(new THREE.CircleGeometry(1400, 48).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({ color: 0x59653a, roughness: 1 }));
  lawn.position.y = -.03;
  lawn.receiveShadow = true;
  scene.add(lawn);
  return { scene, sun };
}

// Light a patch of ground `reach` metres around a point, with shadows.
export function aimSun(sun, reach, x = 0, z = 0) {
  Object.assign(sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: 1, far: 900 });
  sun.shadow.camera.updateProjectionMatrix();
  sun.target.position.set(x, 0, z);
  sun.position.set(-.42, .52, .80).multiplyScalar(300).add(sun.target.position);
}

// --- the shared materials ------------------------------------------------------------------------
export const memory = { textures: 0 };                    // bytes, unpacked
const pictures = new THREE.TextureLoader(), images = new Map(), shared = new Map();
const rules = fetch('library/materials.json').then((r) => r.json());

function picture(name, kind) {
  const file = `library/${name}_${kind}.webp`;
  if (!images.has(file)) images.set(file, pictures.loadAsync(file).then((t) => {
    t.flipY = false;                                       // as in glTF
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = 8;
    if (kind === 'base') t.colorSpace = THREE.SRGBColorSpace;
    memory.textures += t.image.width * t.image.height * 4 * 4 / 3;
    return t;
  }));
  return images.get(file);
}

// A model only names its materials; the pictures come from library/.
function material(name) {
  if (!shared.has(name)) shared.set(name, (async () => {
    const { stains, cutouts } = await rules, cutout = name in cutouts, stain = stains.includes(name);
    const [map, orm, normalMap] = await Promise.all(['base', 'orm', 'normal'].map((kind) => picture(cutouts[name] ?? name, kind)));
    // Unseen faces are gone, so both sides must block the sun.
    const m = new THREE.MeshStandardMaterial({ name, map, normalMap, aoMap: orm, roughnessMap: orm, metalnessMap: orm, metalness: 1, vertexColors: true, shadowSide: THREE.DoubleSide });
    m.normalScale.y = -1;                                  // the pictures are not flipped, see above
    if (stain) Object.assign(m, { transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1 });
    if (cutout) Object.assign(m, { alphaTest: .5, side: THREE.DoubleSide });
    return m;
  })());
  return shared.get(name);
}

const loader = new GLTFLoader();
export async function loadBuilding(file) {
  const { scene: model } = await loader.loadAsync(file);
  const jobs = [];
  model.traverse((o) => {
    if (!o.isMesh) return;
    jobs.push(material(o.material.name).then((m) => {
      o.material = m;
      o.castShadow = !m.transparent;
      o.receiveShadow = true;
    }));
  });
  await Promise.all(jobs);
  return model;
}

// Every building the generator made; none before its first run.
export async function listBuildings() {
  const answer = await fetch('models/generated/index.json'), { buildings } = answer.ok ? await answer.json() : { buildings: {} };
  return Object.fromEntries(Object.entries(buildings).map(([name, b]) => [name, { ...b, file: (level) => `models/generated/${name}-${level}.glb`, levels: { near: 0, far: 90 }, views: viewsOf(b) }]));
}

// Cameras for a building of any size. As in Blender: x right, y into the picture, z up, from the plot's middle.
function viewsOf({ plot: [w, d], top }) {
  const front = -d / 2;
  return {
    corner: allOf([-.62, -1, .3], w, d, top),
    street: { from: [w * .16, front - Math.max(w * .62, top * .95) - 1.5, 1.7], to: [0, front, top * .46], lens: 28 },
    entrance: { from: [-w * .06 - 2, front - 9, 1.8], to: [w * .02, front, 3.4], lens: 28 },
    above: allOf([.7, -1, 1.1], w, d, top),
    behind: allOf([.7, 1, .5], w, d, top),
  };
}

// The camera in this direction that just gets the whole building in, on a 4:3 picture.
function allOf(direction, w, d, top, lens = 45) {
  const away = new THREE.Vector3(...direction).normalize(), right = new THREE.Vector3(0, 0, 1).cross(away).normalize(), up = away.clone().cross(right);
  let far = 0;
  for (const x of [-w / 2, w / 2]) for (const y of [-d / 2, d / 2]) for (const z of [-top / 2, top / 2]) {
    const p = new THREE.Vector3(x, y, z);
    far = Math.max(far, p.dot(away) + Math.max(Math.abs(p.dot(right)) * .75, Math.abs(p.dot(up))) * lens / 18 * 1.03);
  }
  const to = [0, 0, top / 2];
  return { from: away.multiplyScalar(far).toArray().map((c, i) => c + to[i]), to, lens };
}

export function place(camera, { from, to, lens }) {
  const point = ([x, y, z]) => new THREE.Vector3(x, z, -y);
  camera.position.copy(point(from));
  camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(18 / lens));
  camera.lookAt(point(to));
  camera.updateProjectionMatrix();
  return point(to);
}

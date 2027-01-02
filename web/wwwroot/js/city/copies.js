/* Buildings that stand in several places. Each has a few files, from detailed to simple, and every copy shows the one
   for its distance from the camera. All copies that show the same file are drawn in one go.

   The files bring their own pictures, compressed for the graphics card, and may have one animation: a flag that waves.
   Every copy waves at a moment of its own. See 3d-experiments/blender for how they are made. */
import * as THREE from "three";
import { GLTFLoader } from "../three/loaders/GLTFLoader.js";
import { KTX2Loader } from "../three/loaders/KTX2Loader.js";

const SEEN = 3000, EARLY = 1.15;                             // metres from the camera to where the simplest file is fetched; the others, a little before they are shown
const WAVING = 1400;                                         // metres from the camera to where nobody sees a flag move
const AGAIN = 5000;                                          // milliseconds before a file that did not come is asked for again
const APART = 1.7;                                           // seconds between the flag of one copy and the next

export class Copies {
  group = new THREE.Group();
  #models; #loader; #changed; #view = new THREE.Frustum(); #flags = [];

  /* models: [{ levels: [{ from, file }], at: [{ east, north, up, faces }] }]; changed: called when something new can be seen */
  constructor(models, renderer, changed) {
    const pictures = new KTX2Loader().setTranscoderPath(new URL("../three/libs/basis/", import.meta.url).pathname).detectSupport(renderer);
    this.#loader = new GLTFLoader().setKTX2Loader(pictures);
    this.#changed = changed;
    this.#models = models.map(({ levels, at }) => ({
      levels: levels.map((l) => ({ ...l })).sort((a, b) => a.from - b.from),
      spots: at.map(({ east, north, up, faces }) => new THREE.Matrix4().makeRotationY(THREE.MathUtils.degToRad(180 - faces)).setPosition(east, up, -north)),       // unturned, the front looks south
    }));
  }

  /* Gives every copy the file for its distance. Until that has come it shows a simpler one, or else a better one. */
  update(camera) {
    camera.updateMatrixWorld();
    this.#view.setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse), camera.coordinateSystem, camera.reversedDepth);
    this.#flags.length = 0;
    const middle = new THREE.Vector3();
    for (const { levels, spots } of this.#models) {
      const shown = levels.map(() => []);
      spots.forEach((spot, number) => {
        const far = middle.setFromMatrixPosition(spot).distanceTo(camera.position), best = levels.findLastIndex(({ from }) => far >= from);
        levels.forEach((level, i) => far * EARLY > level.from && far < (levels[i + 1]?.from * EARLY || SEEN) && this.#load(level, spots.length));
        const simpler = levels.findIndex(({ parts }, i) => i >= best && parts), i = simpler < 0 ? levels.findLastIndex(({ parts }) => parts) : simpler;
        if (i >= 0) shown[i].push(number);
      });
      levels.forEach(({ parts }, i) => parts?.forEach((part) => this.#lay(part, shown[i], spots, camera)));
    }
  }

  /* Puts one part of a file at all these places. */
  #lay(part, numbers, spots, camera) {
    const { mesh, own, wave } = part, place = new THREE.Matrix4();
    if (part.numbers?.join() !== numbers.join()) {
      part.numbers = numbers;
      numbers.forEach((number, i) => mesh.setMatrixAt(i, place.multiplyMatrices(spots[number], own)));
      mesh.count = numbers.length;
      mesh.visible = numbers.length > 0;
      mesh.instanceMatrix.needsUpdate = true;
      mesh.computeBoundingSphere();
      if (wave) this.#pose(part, part.seconds);
    }
    const around = new THREE.Sphere(new THREE.Vector3(), 30);
    if (wave && numbers.some((number) => around.center.setFromMatrixPosition(spots[number]).distanceTo(camera.position) < WAVING && this.#view.intersectsSphere(around))) this.#flags.push(part);
  }

  /* Whether a flag is on screen, near enough to see it move. */
  get waving() { return this.#flags.length > 0; }

  wave(seconds) {
    for (const part of this.#flags) this.#pose(part, seconds);
  }

  #pose(part, seconds) {
    const { mesh, wave, long } = part;
    part.seconds = seconds;
    part.numbers.forEach((number, i) => mesh.setMorphAt(i, { morphTargetInfluences: wave.evaluate((seconds + number * APART) % long) }));
    mesh.morphTexture.needsUpdate = true;
  }

  #load(level, count) {
    if (level.coming) return;
    level.coming = this.#loader.loadAsync(level.file).then(({ scene, animations: [clip] }) => {
      const parts = [];
      scene.updateMatrixWorld(true);
      scene.traverse((o) => {
        if (!o.isMesh) return;
        for (const picture of [o.material.map, o.material.normalMap, o.material.aoMap]) if (picture) picture.anisotropy = 8;
        o.material.shadowSide = THREE.DoubleSide;            // faces that nobody sees are left out
        const mesh = new THREE.InstancedMesh(o.geometry, o.material, count), moves = o.geometry.morphAttributes.position && clip;
        mesh.castShadow = mesh.receiveShadow = true;
        mesh.visible = false;
        const part = { mesh, own: o.matrixWorld.clone(), seconds: 0, ...(moves && { wave: clip.tracks[0].createInterpolant(), long: clip.duration }) };
        if (moves) for (let i = 0; i < count; i++) mesh.setMorphAt(i, { morphTargetInfluences: part.wave.evaluate(0) });       // now, because the first call decides for how many there is room
        parts.push(part);
      });
      level.parts = parts;
      this.group.add(...parts.map((p) => p.mesh));
      this.#changed();
    }).catch(() => setTimeout(() => level.coming = null, AGAIN));
  }
}

/* What the water reflects: the city once more, seen from as far below the water as the camera is above it, in a small
   picture. All water lies at height 0, so one picture serves the sea, the lakes and the canals. ground.js bends it with
   the ripples and mixes it into the water, more so the flatter the view, as real water does.

   Seen from higher up, water hardly reflects anything. Then the picture is not drawn, and costs nothing. */
import * as THREE from "three";

const FADES = [26, 36];                                      // degrees that the camera looks down: up to here in full, and from here on no reflection
const DIPS = .3;                                             // metres below the water where the view begins, so that no gap shows at its edge
const SHARE = matchMedia("(pointer: coarse)").matches ? .35 : .5;                // of the width and height of the screen; ripples hide that it is coarse

export class Mirror {
  /* For the shader: the picture, where a point of the city is on it, and how much of it to show. */
  shared = { mirror: { value: null }, mirrorView: { value: new THREE.Matrix4() }, mirrored: { value: 0 } };
  #picture = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType }); #below = new THREE.PerspectiveCamera(); #renderer; #ready = 0;

  constructor(renderer) {
    this.#renderer = renderer;
    this.shared.mirror.value = this.#picture.texture;
  }

  /* Is there a reflection to draw? */
  get on() { return this.shared.mirrored.value > 0; }

  /* angle: the degrees that the camera looks down. */
  set angle(angle) { this.shared.mirrored.value = 1 - THREE.MathUtils.smoothstep(angle, ...FADES); }

  /* Has the shaders made that the reflection needs, or the view would stop for a moment when it first appears. Call it when nothing moves. */
  prepare(scene, camera, hidden) {
    const renderer = this.#renderer, { programs } = renderer.info;
    if (this.#ready === programs.length) return;             // no new kind of material since the last time
    renderer.setRenderTarget(this.#picture);
    for (const o of scene.children) if (!hidden.includes(o)) renderer.compile(o, camera, scene);
    renderer.setRenderTarget(null);
    this.#ready = programs.length;
  }

  /* hidden: what is not reflected. That must include the water itself. */
  draw(scene, camera, hidden) {
    const renderer = this.#renderer, { background } = scene, size = renderer.getDrawingBufferSize(new THREE.Vector2()).multiplyScalar(SHARE).ceil();
    this.#picture.setSize(size.x, size.y);
    this.#look(camera);
    const shown = hidden.filter((o) => o.visible), colour = renderer.getClearColor(new THREE.Color()), alpha = renderer.getClearAlpha(), { autoUpdate } = renderer.shadowMap;
    for (const o of shown) o.visible = false;
    scene.background = null;                                 // where there is nothing, the water goes on reflecting the sky
    renderer.setClearColor(0, 0);
    renderer.shadowMap.autoUpdate = false;
    renderer.setRenderTarget(this.#picture);
    renderer.render(scene, this.#below);
    renderer.setRenderTarget(null);
    renderer.shadowMap.autoUpdate = autoUpdate;
    renderer.setClearColor(colour, alpha);
    scene.background = background;
    for (const o of shown) o.visible = true;
  }

  /* Puts the second camera upside down below the water. */
  #look({ position, quaternion, fov, aspect, near, far }) {
    const below = this.#below, over = (v) => v.setY(-v.y);
    Object.assign(below, { fov, aspect, near, far });
    below.position.copy(over(position.clone()));
    below.up.copy(over(new THREE.Vector3(0, 1, 0).applyQuaternion(quaternion)));
    below.lookAt(over(new THREE.Vector3(0, 0, -1).applyQuaternion(quaternion)).add(below.position));
    below.updateProjectionMatrix();
    below.updateMatrixWorld();
    this.shared.mirrorView.value.multiplyMatrices(below.projectionMatrix, below.matrixWorldInverse);
    this.#cutAtWater();
  }

  /* The view begins at the water, or it would show what buildings have below it. For that the near plane is laid along
     the water, and the far plane tilts with it so that it still takes in everything (Lengyel, Oblique View Frustum). */
  #cutAtWater() {
    const { fov, aspect, far, reversedDepth, matrixWorldInverse, projectionMatrix: { elements } } = this.#below;
    const { normal, constant } = new THREE.Plane(new THREE.Vector3(0, 1, 0), DIPS).applyMatrix4(matrixWorldInverse), high = Math.tan(THREE.MathUtils.degToRad(fov / 2)) * far;
    const corner = new THREE.Vector3(Math.sign(normal.x) * high * aspect, Math.sign(normal.y) * high, -far), much = (reversedDepth ? -1 : 2) * far / (normal.dot(corner) + constant);
    [normal.x, normal.y, normal.z, constant].forEach((n, i) => elements[i * 4 + 2] = n * much + (i === 2 ? (reversedDepth ? -1 : 1) : 0));
  }
}

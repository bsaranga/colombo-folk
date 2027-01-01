/* Trees and undergrowth. Near the camera a plant is a small model; farther away it is one flat card that
   always faces the viewer and shows the plant from the nearest of 40 directions.

   Each plant in a file has eight bytes: east and north within its square, kind, size in hundredths,
   turn, and a chance that decides which ones are left out first with distance.

   See 3d-experiments/library/plants for the models, and scripts/terrain.py for where they grow. */
import * as THREE from "three";
import { GLTFLoader } from "../three/loaders/GLTFLoader.js";

/* Metres from the camera to where the last model of a kind gives way to its card, or to nothing. */
const MODELS = { palm: 210, "rain-tree": 210, mango: 180, "slender-tree": 180, banana: 130, bush: 130, shrub: 230, fern: 130, "broad-leaf": 150, "tall-grass": 150 };
const MOVED = 9;                                             // metres the camera moves before the models are laid out again
const CARDS = { trees: [1100, 4200], under: [260, 800] };    // from here on cards are left out, and here none remain
const TURNED = .985;                                         // and how far it turns, as the cosine
const CLEAR = { ahead: 10, radius: 12 };                     // no crown in this ball in front of the camera, so that it never looks at a single leaf
const PHONE = matchMedia("(pointer: coarse)").matches ? .65 : 1;

const pictures = new THREE.TextureLoader();

async function sheet(file, colour) {
  const texture = await pictures.loadAsync(file);
  texture.flipY = false;
  texture.anisotropy = 4;
  if (colour) texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

/* A leaf gets thinner in smaller versions of its picture. This keeps crowns as full as they are near. */
const FULLER = /* glsl */`
  #include <map_fragment>
  { vec2 size = vec2(textureSize(map, 0)) , a = dFdx(vMapUv) * size, b = dFdy(vMapUv) * size;
    diffuseColor.a *= 1. + max(0., .5 * log2(max(dot(a, a), dot(b, b)))) * .28; }
`;

/* Leaves let light through: some of the sun on the far side of a crown reaches the viewer. */
const GLOW = /* glsl */`
  #include <lights_fragment_end>
  #if NUM_DIR_LIGHTS > 0
    reflectedLight.directDiffuse += diffuseColor.rgb * directionalLights[0].color * .055 * (1. - saturate(dot(normal, directionalLights[0].direction)));
  #endif
`;

/* And they do not shine: even a little of the white sky in every leaf would make a dark tree pale. */
const DULL = /* glsl */`
  #include <lights_physical_fragment>
  material.specularColor = material.specularColorBlended = vec3(.006);
  material.specularF90 = .1;
`;

// --- cards --------------------------------------------------------------------------------------
const TURN = /* glsl */`
  attribute vec3 place;
  attribute vec4 look;                                       // kind, size, turn, chance, from 0 to 1
  uniform vec3 eye, toSun;
  uniform vec2 thin;
  uniform vec4 spot[KINDS], shape[KINDS];                    // on the sheet, metres around the middle, metres of models; the middle
  uniform float frame, sheet, heights[5];
  varying mat3 vFacing;
`;
const FACE = /* glsl */`
  int kind = int(look.x * 255. + .5);
  float big = look.y * 2.55, angle = look.z * 6.2832, reach = spot[kind].z * big, far = distance(eye, (modelMatrix * vec4(place, 1.)).xyz);
  float c = cos(angle), s = sin(angle);
  vec3 m = shape[kind].xyz * big;
  vec3 middle = (modelMatrix * vec4(place + vec3(m.x * c - m.y * s, m.z, -(m.x * s + m.y * c)), 1.)).xyz;
  // The sun's view for shadows has no single point that it looks from.
  vec3 back = vec3(viewMatrix[0][2], viewMatrix[1][2], viewMatrix[2][2]);
  vec3 toViewer = projectionMatrix[2][3] == 0. ? back : normalize(cameraPosition - middle);
  vec3 right = normalize(vec3(toViewer.z, 0., -toViewer.x) + vec3(1e-5, 0., 0.)), above = cross(toViewer, right);
  float around = mod(floor((atan(-toViewer.z, toViewer.x) - angle) / 6.2832 * 8. + look.w * .5 + .25), 8.);
  float high = degrees(asin(clamp(toViewer.y, -1., 1.))), row = 0.;
  for (int i = 1; i < 5; i++) if (high > (heights[i - 1] + heights[i]) * .5) row = float(i);
  // Near ones are models; of distant ones some are left out and the rest grow a little.
  float lost = smoothstep(thin.x, thin.y, far);
  float shown = step(spot[kind].w * (.6 + .4 * look.w), far) * step(lost, look.w * .98 + .01) * (1. + .45 * lost);
  vec3 transformed = place;
  vec3 world = middle + (right * position.x + above * position.y) * reach * shown;
  vec2 cell = vec2(spot[kind].x + (around + .5) * frame, spot[kind].y + (row + .5) * frame) + position.xy * (frame * .5 - 1. / sheet);
  vMapUv = vec2(cell.x, 1. - cell.y);
  vFacing = mat3(viewMatrix) * mat3(right, above, toViewer);
`;

function turned(material, shared, kinds) {
  material.defines = { ...material.defines, KINDS: kinds };
  material.customProgramCacheKey = () => "card";
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, shared);
    shader.vertexShader = shader.vertexShader.replace("#include <common>", `#include <common>\n${TURN}`)
      .replace("#include <uv_vertex>", "")
      .replace("#include <begin_vertex>", FACE)
      .replace("#include <project_vertex>", "vec4 mvPosition = viewMatrix * vec4(world, 1.);\ngl_Position = projectionMatrix * mvPosition;")
      // A card would stand half in its own shadow: it looks for shadows on its sunny side instead.
      .replace("#include <worldpos_vertex>", "vec4 worldPosition = vec4(world + toSun * reach * .9, 1.);");
    shader.fragmentShader = shader.fragmentShader.replace("#include <common>", "#include <common>\nvarying mat3 vFacing;\nuniform sampler2D normals;")
      .replace("#include <map_fragment>", FULLER)
      .replace("#include <normal_fragment_maps>", "normal = normalize(vFacing * (texture2D(normals, vMapUv).xyz * 2. - 1.));")
      .replace("#include <lights_fragment_end>", GLOW).replace("#include <lights_physical_fragment>", DULL);
  };
  return material;
}

// --- all plants -----------------------------------------------------------------------------------
export class Plants {
  group = new THREE.Group();
  #fields = new Map(); #kinds; #models = []; #card; #cards; #shadow; #shared; #eye = new THREE.Vector3(0, 1e6, 0); #ahead = new THREE.Vector3(); #stale = true;

  /* about: the plants as the page describes them. sun: the direction to it. */
  static async load(about, sun) {
    const plants = new Plants(), names = Object.keys(about.kinds);
    const [near, far, normals, { scene }] = await Promise.all([sheet(about.near, true), sheet(about.far, true), sheet(about.normals), new GLTFLoader().loadAsync(about.models)]);
    plants.#kinds = names;
    plants.#shared = {
      eye: { value: plants.#eye }, toSun: { value: sun }, thin: { value: new THREE.Vector2() }, normals: { value: normals }, heights: { value: about.up }, frame: { value: about.frame }, sheet: { value: far.image.width },
      spot: { value: names.map((n) => { const f = about.kinds[n].far; return f ? new THREE.Vector4(f.x, f.y, f.reach, MODELS[n] * PHONE) : new THREE.Vector4(); }) },
      shape: { value: names.map((n) => new THREE.Vector4(...(about.kinds[n].far?.middle ?? [0, 0, 0]), 0)) },
    };
    const cards = (kind) => {
      const shared = { ...plants.#shared, thin: { value: new THREE.Vector2(...CARDS[kind]) } };
      return {
        seen: turned(new THREE.MeshStandardMaterial({ map: far, alphaTest: .42, alphaToCoverage: true, roughness: 1, side: THREE.DoubleSide }), shared, names.length),
        shadow: turned(new THREE.MeshDepthMaterial({ map: far, alphaTest: .42, side: THREE.DoubleSide }), shared, names.length),
      };
    };
    plants.#cards = { trees: cards("trees"), under: cards("under") };
    plants.#card = { index: new THREE.BufferAttribute(new Uint16Array([0, 1, 2, 0, 2, 3]), 1), position: new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0]), 3) };

    const leaves = new THREE.MeshStandardMaterial({ map: near, alphaTest: .42, alphaToCoverage: true, roughness: 1, side: THREE.DoubleSide, vertexColors: true });
    leaves.customProgramCacheKey = () => "leaves";
    leaves.onBeforeCompile = (shader) => {
      shader.fragmentShader = shader.fragmentShader.replace("#include <map_fragment>", FULLER).replace("#include <lights_fragment_end>", GLOW).replace("#include <lights_physical_fragment>", DULL)
        .replace("#include <normal_fragment_begin>", "vec3 normal = normalize(vNormal), nonPerturbedNormal = normal;");    // a leaf is lit the same from both sides
    };
    const shapes = new Map();
    scene.traverse((o) => o.isMesh && shapes.set(o.material.name, o.geometry));
    plants.#models = names.map((name) => ({ name, reach: MODELS[name] * PHONE, shape: shapes.get(name), leaves, mesh: null, middle: about.kinds[name].height * .6, wide: about.kinds[name].wide * .45 }));
    return plants;
  }

  /* The plants of one square, from its file. kind: trees or under. */
  sow(name, kind, bytes, { east, north, size }, heights) {
    const data = new DataView(bytes), count = bytes.byteLength / 8, place = new Float32Array(count * 3), look = new Uint8Array(count * 4), cards = [];
    let low = Infinity, high = -Infinity;
    for (let i = 0; i < count; i++) {
      const x = data.getUint16(i * 8, true) / 65535 * size - size / 2, y = data.getUint16(i * 8 + 2, true) / 65535 * size - size / 2, up = heights.at(east + x, north + y) - .08;
      place.set([x, up, -y], i * 3);
      look.set(new Uint8Array(bytes, i * 8 + 4, 4), i * 4);
      if (this.#shared.spot.value[look[i * 4]].z) cards.push(i);
      low = Math.min(low, up); high = Math.max(high, up);
    }
    const field = { east, north, size, place, look, count, kind };
    if (cards.length) {
      const last = cards.length, shape = new THREE.InstancedBufferGeometry();       // kinds without cards come last in the file
      shape.setIndex(this.#card.index).setAttribute("position", this.#card.position);
      shape.setAttribute("place", new THREE.InstancedBufferAttribute(place.subarray(0, last * 3), 3)).setAttribute("look", new THREE.InstancedBufferAttribute(look.subarray(0, last * 4), 4, true));
      shape.instanceCount = last;
      shape.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, (low + high) / 2 + 8, 0), size * .71 + 20);
      field.mesh = new THREE.Mesh(shape, this.#cards[kind].seen);
      field.mesh.customDepthMaterial = this.#cards[kind].shadow;
      field.mesh.position.set(east, 0, -north);
      field.mesh.castShadow = field.mesh.receiveShadow = true;
      this.group.add(field.mesh);
    }
    this.#fields.set(`${kind}:${name}`, field);
    this.#stale = true;
  }

  clear(name, kind) {
    const field = this.#fields.get(`${kind}:${name}`);
    if (!field) return;
    if (field.mesh) { this.group.remove(field.mesh); field.mesh.geometry.dispose(); }
    this.#fields.delete(`${kind}:${name}`);
    this.#stale = true;
  }

  /* Puts models where the camera is near. ahead: the direction it looks in. */
  update(camera, ahead) {
    if (!this.#stale && camera.distanceTo(this.#eye) < MOVED && ahead.dot(this.#ahead) > TURNED) return;
    this.#stale = false;
    this.#eye.copy(camera);
    this.#ahead.copy(ahead);
    const open = ahead.clone().multiplyScalar(CLEAR.ahead);
    const reach = this.#models.map((m) => m.reach), most = Math.max(...reach), found = this.#models.map(() => []);
    for (const { east, north, size, place, look, count } of this.#fields.values()) {
      const x = camera.x - east, z = camera.z + north, half = size / 2;
      if (Math.hypot(Math.max(0, Math.abs(x) - half), Math.max(0, Math.abs(z) - half), Math.max(0, camera.y - 60)) > most) continue;
      for (let i = 0; i < count; i++) {
        const k = look[i * 4], limit = reach[k] * (.6 + .4 * look[i * 4 + 3] / 255), a = place[i * 3] - x, b = place[i * 3 + 1] - camera.y, c = place[i * 3 + 2] - z;
        if (a * a + b * b + c * c > limit * limit) continue;
        const big = look[i * 4 + 1] / 100, { middle, wide } = this.#models[k];
        if (Math.hypot(a - open.x, b + middle * big - open.y, c - open.z) > CLEAR.radius + wide * big) found[k].push(place[i * 3] + east, place[i * 3 + 1], place[i * 3 + 2] - north, big, look[i * 4 + 2] / 255 * Math.PI * 2);
      }
    }
    found.forEach((list, k) => this.#plant(this.#models[k], list));
  }

  #plant(model, list) {
    const count = list.length / 5;
    if (!model.mesh || model.mesh.instanceMatrix.count < count) {
      if (!count) return;
      if (model.mesh) { this.group.remove(model.mesh); model.mesh.dispose(); }
      model.mesh = new THREE.InstancedMesh(model.shape, model.leaves, Math.ceil(count * 1.4) + 20);
      model.mesh.castShadow = model.mesh.receiveShadow = true;
      model.mesh.frustumCulled = false;
      this.group.add(model.mesh);
    }
    const at = model.mesh.instanceMatrix.array;
    for (let i = 0; i < count; i++) {
      const [x, y, z, big, turn] = list.slice(i * 5, i * 5 + 5), c = Math.cos(turn) * big, s = Math.sin(turn) * big;
      at.set([c, 0, -s, 0, 0, big, 0, 0, s, 0, c, 0, x, y, z, 1], i * 16);
    }
    model.mesh.count = count;
    model.mesh.visible = count > 0;
    model.mesh.instanceMatrix.needsUpdate = true;
  }
}

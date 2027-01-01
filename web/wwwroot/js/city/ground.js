/* The land under the city: its heights, and one surface that shows streets, water, grass and sand.

   scripts/terrain.py draws small pictures of each square: how far every point is from the edge of a street
   and of the water, how closely built it is, how green and how sandy. The shader below lays cobbles,
   flagstones, red earth, grass and so on accordingly. Distances stay sharp when they are enlarged, so a
   picture with one pixel to the metre is enough.

   The land ends sharply at the edge of the region: there is nothing beyond it.

   Metres all the way: x is east, y is up and z is south of the map origin. */
import * as THREE from "three";
import { GLTFLoader } from "../three/loaders/GLTFLoader.js";

const SKIRT = 5;                                             // metres that the rim of a square hangs down, to hide gaps to the next one
const pictures = new THREE.TextureLoader();

// --- heights -----------------------------------------------------------------------------------
export class Heights {
  constructor({ step, count }, bytes) {
    Object.assign(this, { step, count, half: (count - 1) * step / 2, values: new Int16Array(bytes, 0, count * count), inside: new Uint8Array(bytes, count * count * 2) });
  }

  /* Does this cell lie wholly inside the region? */
  whole(column, row) {
    const i = row * (this.count - 1) + column;
    return (this.inside[i >> 3] >> (i & 7) & 1) === 1;
  }

  /* Metres above the sea. Between the points lie flat triangles, as they are drawn. */
  at(east, north) {
    const { step, count, half, values } = this, last = count - 1.0001;
    const x = Math.min(Math.max((east + half) / step, 0), last), y = Math.min(Math.max((north + half) / step, 0), last);
    const i = Math.floor(x), j = Math.floor(y), u = x - i, v = y - j, k = j * count + i;
    const here = values[k], across = values[k + count + 1];
    return (u >= v ? here + (values[k + 1] - here) * u + (across - values[k + 1]) * v
      : here + (across - values[k + count]) * u + (values[k + count] - here) * v) / 100;
  }
}

/* One square as a grid of triangles with a rim that hangs down, without the cells that are not wholly inside the region. */
function surface(grid, column, row, cells) {
  const { step, count, values } = grid, side = cells + 1, at = [], normal = [], keep = (i, j) => grid.whole(column + i, row + j);
  const height = (i, j) => values[Math.min(Math.max(j, 0), count - 1) * count + Math.min(Math.max(i, 0), count - 1)] / 100;
  const middle = cells * step / 2;
  const put = (i, j, drop) => {
    const x = height(column + i - 1, row + j) - height(column + i + 1, row + j), z = height(column + i, row + j + 1) - height(column + i, row + j - 1), long = Math.hypot(x, 2 * step, z);
    at.push(i * step - middle, height(column + i, row + j) - drop, middle - j * step);
    normal.push(x / long, 2 * step / long, z / long);
  };
  for (let j = 0; j < side; j++) for (let i = 0; i < side; i++) put(i, j, 0);
  const last = cells - 1;                                    // point, side, and the cell behind the piece of rim that starts there
  const rim = [...Array(cells).keys()].flatMap((i) => [[i, 0, 0, i, 0], [cells, i, 1, last, i], [cells - i, cells, 2, last - i, last], [0, cells - i, 3, 0, last - i]]).sort((a, b) => a[2] - b[2]);
  for (const [i, j] of rim) put(i, j, SKIRT);
  const index = (every) => {
    const out = [];
    for (let j = 0; j < cells; j += every) for (let i = 0; i < cells; i += every) {
      if (!keep(i, j)) continue;
      const k = j * side + i, right = k + every, up = k + every * side;
      out.push(k, right, up + every, k, up + every, up);
    }
    for (let n = 0; n < rim.length; n += every) {
      if (!keep(rim[n][3], rim[n][4])) continue;
      const m = (n + every) % rim.length, a = rim[n][1] * side + rim[n][0], b = rim[m][1] * side + rim[m][0], c = side * side + n, d = side * side + m;
      out.push(a, c, d, a, d, b);
    }
    return new THREE.BufferAttribute(new Uint16Array(out), 1);
  };
  const shape = new THREE.BufferGeometry();
  shape.setAttribute("position", new THREE.BufferAttribute(new Float32Array(at), 3)).setAttribute("normal", new THREE.BufferAttribute(new Float32Array(normal), 3));
  let whole = true;
  for (let j = 0; j < cells; j++) for (let i = 0; i < cells; i++) whole &&= keep(i, j);
  return { shape, index, whole };
}

// --- pictures ----------------------------------------------------------------------------------
/* All kinds of ground, one under the other in one picture, as layers of one texture. */
async function layers(file, colour) {
  const image = await createImageBitmap(await (await fetch(file)).blob(), { colorSpaceConversion: "none", premultiplyAlpha: "none" });
  const canvas = new OffscreenCanvas(image.width, image.height), pen = canvas.getContext("2d", { willReadFrequently: true });
  pen.drawImage(image, 0, 0);
  const { data } = pen.getImageData(0, 0, image.width, image.height);
  const texture = new THREE.DataArrayTexture(new Uint8Array(data.buffer), image.width, image.width, image.height / image.width);
  Object.assign(texture, { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, generateMipmaps: true, anisotropy: 8 });
  if (colour) texture.colorSpace = THREE.SRGBColorSpace;
  texture.needsUpdate = true;
  return texture;
}

/* One of the pictures of a square. */
async function field(file, grey) {
  const texture = await pictures.loadAsync(file);
  texture.flipY = false;
  if (grey) texture.format = THREE.RedFormat;
  texture.anisotropy = 4;
  return texture;
}

/* Soft blotches in four channels, from 0 to 1, that repeat without a seam. */
function blotches(size = 256) {
  let seed = 7;
  const dice = () => (seed = (seed * 16807) % 2147483647) / 2147483647, data = new Uint8Array(size * size * 4);
  for (let channel = 0; channel < 4; channel++) {
    const sum = new Float32Array(size * size);
    for (const [few, much] of [[5, 1], [11, .6], [23, .4], [51, .25], [101, .15]]) {
      const grid = Float32Array.from({ length: few * few }, dice), ease = (t) => t * t * (3 - 2 * t);
      for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
        const u = x / size * few, v = y / size * few, i = Math.floor(u), j = Math.floor(v), s = ease(u - i), t = ease(v - j), k = (i + 1) % few, l = (j + 1) % few;
        sum[y * size + x] += much * ((grid[j * few + i] * (1 - s) + grid[j * few + k] * s) * (1 - t) + (grid[l * few + i] * (1 - s) + grid[l * few + k] * s) * t);
      }
    }
    for (let i = 0; i < sum.length; i++) data[i * 4 + channel] = Math.min(255, Math.max(0, (sum[i] / 2.4 - .5) * 2.1 + .5) * 255);
  }
  const texture = new THREE.DataTexture(data, size, size);
  Object.assign(texture, { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, generateMipmaps: true });
  texture.needsUpdate = true;
  return texture;
}

// --- the shader --------------------------------------------------------------------------------
const PARTS = /* glsl */`
  precision highp sampler2DArray;
  varying vec3 vGround;
  uniform sampler2DArray kinds, reliefs;
  uniform sampler2D streets, waters, covers, blotches;
  uniform vec4 streetFrame, waterFrame, coverFrame;          // west, north, metres across, metres to white
  uniform float sizes[8], distant;
  vec2 lean;
  float roughly;

  float metres(sampler2D picture, vec4 frame, vec2 spot) {
    return (texture2D(picture, vec2(spot.x - frame.x, frame.y - spot.y) / frame.z).r * 255. - 128.) / 127. * frame.w;
  }
`;

const LAY = /* glsl */`
  vec2 spot = vec2(vGround.x, -vGround.z);
  vec4 fine = texture2D(blotches, spot / 43.), broad = texture2D(blotches, spot / 390.);
  float street = metres(streets, streetFrame, spot), water = metres(waters, waterFrame, spot);
  vec3 cover = texture2D(covers, vec2(spot.x - coverFrame.x, coverFrame.y - spot.y) / coverFrame.z).rgb;
  float town = smoothstep(.38, .62, cover.r + (broad.g - .5) * .3 + (fine.g - .5) * .16);

  // Streets: clean edges in town, ragged ones in the country, where grass creeps in.
  float blur = fwidth(street) * .6;
  float edge = street + mix((fine.r - .5) * 2.6 + (fine.a - .5) * 1.2, 0., town);
  float road = smoothstep(-mix(.9, .1, town) - blur, mix(.9, .1, town) + blur, edge);
  float footway = smoothstep(-2.5 - blur, -2.3 + blur, street) * (1. - road) * town;
  float quay = smoothstep(-5., -4.6, water) * town * (1. - road);
  float worn = (1. - town) * road * smoothstep(.62, .8, fine.b) * smoothstep(2.6, .4, edge);
  road -= worn * .75;
  float bare = clamp(1. - road - footway - quay, 0., 1.);

  float sandy = cover.b * smoothstep(.2, .5, cover.b + (fine.r - .5) * .4) * bare;
  bare -= sandy;
  float green = cover.g + (fine.b - .5) * .55 + (broad.r - .5) * .3 - town * .25;
  float grass = smoothstep(.28, .5, green), forest = smoothstep(.78, 1.02, green);
  float stony = (1. - grass) * smoothstep(.55, .7, fine.a) * .7;

  float part[8];
  part[0] = road * town;
  part[1] = clamp(footway + quay, 0., 1.);
  part[2] = road * (1. - town) + bare * (1. - grass) * (1. - stony) * (1. - town) * .55;
  part[3] = bare * (1. - grass) * (1. - stony) * mix(.45, 1., town);
  part[4] = bare * grass * (1. - forest);
  part[5] = bare * grass * forest;
  part[6] = sandy;
  part[7] = bare * stony;

  // What stands out most covers the rest: earth fills the joints between cobbles first.
  vec3 colour = vec3(0.);
  lean = vec2(0.);
  roughly = 0.;
  float total = 0.;
  vec2 east = dFdx(spot), north = dFdy(spot);
  for (int i = 0; i < 8; i++) {
    if (part[i] < .02) continue;
    vec2 flip = vec2(1., -1.) / sizes[i], at = spot * flip;
    vec3 relief = textureGrad(reliefs, vec3(at, float(i)), east * flip, north * flip).rgb;
    vec3 tone = textureGrad(kinds, vec3(at, float(i)), east * flip, north * flip).rgb;
    float much = part[i] * (relief.b * .9 + .1 + part[i]);
    if (i < 2) tone *= .5 + .6 * relief.b;
    else if (i == 2) tone = mix(tone, vec3(dot(tone, vec3(.3, .6, .1))), .2) * vec3(.78, .76, .74);
    else if (i == 3) tone *= vec3(.74, .70, .62);
    colour += tone * much;
    lean += (relief.rg * 2. - 1.) * much;
    roughly += (i == 0 ? .78 : i == 1 ? .84 : .97) * much;
    total += much;
  }
  colour /= total; lean /= total; roughly /= total;

  colour *= .74 + .34 * fine.g + .2 * broad.b;                                    // no two places alike
  colour *= 1. - .4 * town * exp(-abs(street) * 5.) * (1. - distant);             // the gutter
  colour *= 1. - .22 * (1. - town) * road * exp(-pow((street - 1.1) * 2.2, 2.));  // ruts
  colour *= 1. - .35 * smoothstep(-3., 0., water) * (1. - quay);                  // damp banks
  colour = mix(colour, colour * vec3(.52, .6, .42), distant * max(smoothstep(.55, .95, cover.g), (1. - town) * .6));     // trees that are too far to be drawn

  float wet = smoothstep(-.25 - fwidth(water), .25 + fwidth(water), water + (fine.r - .5) * .9 * (1. - town)) * (1. - smoothstep(-.3, .3, street));
  vec3 sea = mix(vec3(.075, .135, .105), vec3(.030, .135, .150), smoothstep(3., 16., water));
  sea = mix(sea, vec3(.012, .070, .098), smoothstep(14., 30., water)) * (.85 + .3 * broad.r);
  sea = mix(sea, vec3(.16, .25, .2), (1. - smoothstep(0., 2.2, water)) * .45);
  diffuseColor.rgb = mix(colour, sea, wet);
  roughly = mix(roughly, .16, wet);
  vec2 ripple = (texture2D(blotches, spot / 23.).rg + texture2D(blotches, spot.yx / 9.).ba - 1.) * .055;
  lean = mix(lean, ripple, wet);
`;

function material(shared, own) {
  const m = new THREE.MeshStandardMaterial({ roughness: 1 });
  m.customProgramCacheKey = () => "ground";
  m.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, shared, own);
    shader.vertexShader = shader.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vGround;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvGround = (modelMatrix * vec4(position, 1.)).xyz;");
    shader.fragmentShader = shader.fragmentShader.replace("#include <common>", `#include <common>\n${PARTS}`)
      .replace("#include <map_fragment>", LAY)
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = roughly;")
      .replace("#include <lights_physical_fragment>", "#include <lights_physical_fragment>\nmaterial.specularColor = material.specularColorBlended = mix(vec3(.012), vec3(.03), wet);")     // dry earth and grass do not shine
      .replace("#include <normal_fragment_maps>", "normal = normalize(normal + (viewMatrix * vec4(lean.x, 0., -lean.y, 0.)).xyz);");
  };
  return m;
}

// --- the land ----------------------------------------------------------------------------------
export class Land {
  group = new THREE.Group();
  #squares = new Map(); #about; #shared; #whole; #dry; #edges = new Map();

  /* about: the city as the page describes it. */
  static async load(about) {
    const land = new Land(), bytes = fetch(about.heightsFile).then((r) => r.arrayBuffer());
    const [{ scene }, kinds, reliefs, streets, waters, covers] = await Promise.all([new GLTFLoader().loadAsync(about.rim), layers(about.kinds, true), layers(about.reliefs), field(about.whole.streets, true), field(about.whole.water, true), field(about.whole.cover)]);
    land.#about = about;
    scene.traverse((o) => o.isMesh && land.#edges.set(o.material.name, o.geometry));
    land.heights = new Heights(about.heights, await bytes);
    land.#shared = { kinds: { value: kinds }, reliefs: { value: reliefs }, blotches: { value: blotches() }, sizes: { value: about.layers } };
    const half = 6144;
    land.#whole = { streets, waters, covers, streetFrame: [-half, half, half * 2, 12.7], waterFrame: [-half, half, half * 2, 127], coverFrame: [-half, half, half * 2, 1], distant: 1 };
    land.#dry = Object.assign(new THREE.DataTexture(new Uint8Array([0]), 1, 1, THREE.RedFormat), { needsUpdate: true });
    land.#build();
    return land;
  }

  #build() {
    const { block, west, south, ground } = this.#about, cells = block / this.heights.step;
    let all;
    for (const name of Object.keys(ground)) {
      const [c, r] = name.split("-").map(Number), { shape, index, whole } = surface(this.heights, c * cells, r * cells, cells);
      // Squares that lie inside share their triangles. The others are always drawn finely, to fit the edge.
      const fine = whole ? (all ??= { fine: index(1), coarse: index(2) }).fine : index(1), coarse = whole ? all.coarse : fine;
      shape.setIndex(coarse);
      const own = Object.fromEntries(Object.entries(this.#whole).map(([key, value]) => [key, { value: Array.isArray(value) ? new THREE.Vector4(...value) : value }]));
      const mesh = new THREE.Mesh(shape, material(this.#shared, own)), edge = this.#edges.get(name);
      mesh.position.set(west + (c + .5) * block, 0, -(south + (r + .5) * block));
      if (edge) mesh.add(new THREE.Mesh(edge, mesh.material));
      mesh.traverse((o) => o.receiveShadow = true);
      this.group.add(mesh);
      this.#squares.set(name, { mesh, own, fine, coarse });
    }
  }

  /* Shows a square in all its detail. */
  async sharpen(name) {
    const { ground, water } = this.#about, { mesh, own, fine } = this.#squares.get(name), [column, row] = name.split("-").map(Number);
    const [streets, covers, waters] = await Promise.all([field(ground[name].streets, true), field(ground[name].cover), name in water ? field(water[name], true) : this.#dry]);
    const { block, west, south } = this.#about, across = 1024, rim = (across - block) / 2;
    const frame = (reach) => new THREE.Vector4(west + column * block - rim, south + (row + 1) * block + rim, across, reach);
    for (const [key, value] of Object.entries({ streets, waters, covers, streetFrame: frame(12.7), waterFrame: frame(31), coverFrame: frame(1), distant: 0 })) own[key].value = value;
    mesh.geometry.setIndex(fine);
  }

  /* And as before, to save memory. */
  blur(name) {
    const { mesh, own, coarse } = this.#squares.get(name);
    for (const key of ["streets", "covers", "waters"]) if (own[key].value !== this.#dry) own[key].value.dispose();
    for (const [key, value] of Object.entries(this.#whole)) own[key].value = Array.isArray(value) ? new THREE.Vector4(...value) : value;
    mesh.geometry.setIndex(coarse);
  }
}

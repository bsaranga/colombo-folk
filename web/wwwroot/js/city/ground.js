/* The land under the city: its heights, and one surface that shows streets, water, grass and sand.

   scripts/terrain.py draws small pictures of each square: how far every point is from the edge of a street
   and of the water, how closely built it is, how green and how sandy. The shader below lays cobbles,
   flagstones, red earth, grass and so on accordingly. Distances stay sharp when they are enlarged, so a
   picture with one pixel to the metre is enough.

   Water is part of that surface. scripts/waters.py says which of it is sea, when the crests of the swell
   arrive and what colour it is. The sea rolls in, breaks and runs up the beach; lakes and canals lie still.
   mirror.js draws what it reflects.

   The land ends sharply at the edge of the region: there is nothing beyond it.

   Metres all the way: x is east, y is up and z is south of the map origin. */
import * as THREE from "three";
import { GLTFLoader } from "../three/loaders/GLTFLoader.js";

const SWELL = 9, WIND = [1.9, .8];                           // seconds from one crest to the next, and metres a second that the small waves move: long ones and short ones
const VIVID = 1.6;                                           // how bright buildings are in the water: 1 is as in nature, where the sky outshines them
const SKIRT = 5;                                             // metres that the rim of a square hangs down, to hide gaps to the next one
const PATCH = 8;                                             // steps of the heights, both ways, of the patches in which it is remembered where water is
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

  /* Does this point lie in the region, or so close to it that the land, which is cut along its edge, may reach it? */
  near(column, row) {
    for (let j = Math.max(row - 2, 0); j < Math.min(row + 2, this.count - 1); j++) for (let i = Math.max(column - 2, 0); i < Math.min(column + 2, this.count - 1); i++) if (this.whole(i, j)) return true;
    return false;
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

/* A picture that repeats. */
async function tiling(file) {
  return Object.assign(await field(file), { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, anisotropy: 8 });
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
  uniform sampler2D swells, tones, waves;
  uniform vec4 wholeFrame;                                   // what swells and tones cover
  uniform vec3 moment;                                       // how much of a swell has passed, and how far the small waves have moved, in pictures
  uniform sampler2D mirror;                                  // what the water reflects, and where a point of the city is on that picture
  uniform mat4 mirrorView;
  uniform float mirrored;                                    // how much of it to show
  vec2 lean, east, north;                                    // east and north: metres from this pixel to the next
  float roughly, wet, shine, glassy;

  float metres(sampler2D picture, vec4 frame, vec2 spot) {
    return (texture2D(picture, vec2(spot.x - frame.x, frame.y - spot.y) / frame.z).r * 255. - 128.) / 127. * frame.w;
  }

  vec4 whole(sampler2D picture, vec2 spot) {
    vec2 flip = vec2(1., -1.) / wholeFrame.z;
    return textureGrad(picture, (spot - wholeFrame.xy) * flip, east * flip, north * flip);
  }

  /* Small waves that run in this direction; the picture is so many metres across. Red and green: how the water leans; blue: foam. */
  vec3 small(vec2 spot, vec2 ahead, float across, float moved) {
    mat2 turn = mat2(ahead.x, -ahead.y, ahead.y, ahead.x);   // to where ahead is east
    vec2 flip = vec2(1., -1.) / across;
    vec3 found = textureGrad(waves, turn * spot * flip - vec2(moved, 0.), turn * east * flip, turn * north * flip).rgb;
    return vec3((found.rg * 8. - 4.) * turn, found.b);
  }

  /* What a ripple that leans like this reflects. far: metres from the water to the buildings, more or less. */
  vec4 glimpse(vec3 sight, vec2 leans, float far) {
    vec3 ray = reflect(sight, normalize(vec3(leans.x, 1., -leans.y)));
    vec4 at = mirrorView * vec4(vGround.x + ray.x * far, abs(ray.y) * far, vGround.z + ray.z * far, 1.);
    return textureLod(mirror, at.xy / at.w * .5 + .5, 0.);
  }

  /* The ripples that are too small to see draw it out towards the viewer. */
  vec4 reflection(float water) {
    vec3 sight = normalize(vGround - cameraPosition);
    vec2 ahead = normalize(vec2(sight.x, -sight.z)) * roughly * roughly;
    float far = clamp(water, 0., 60.) + 8.;
    return glimpse(sight, lean, far) * .32 + (glimpse(sight, lean - ahead * .5, far) + glimpse(sight, lean + ahead * .5, far)) * .23 + (glimpse(sight, lean - ahead, far) + glimpse(sight, lean + ahead, far)) * .11;
  }

  float turned(vec2 a, vec2 b) { return a.x * b.y - a.y * b.x; }

  /* Lays water over the ground that is there. water: metres from its edge, above 0 in it. */
  void flood(inout vec3 colour, vec2 spot, float water, float over, float town, vec3 cover, vec4 fine, vec4 broad) {
    vec3 swell = whole(swells, spot).rgb;
    vec4 tone = whole(tones, spot);
    float kind = tone.a * 2. - 1., salt = smoothstep(.06, .22, kind), open = smoothstep(.36, .95, kind) * salt;
    float pixel = max(length(east), length(north)), shore = mix(water, swell.b * swell.b * 420., smoothstep(16., 27., water) * salt);

    // The swell. Since: how much of a wave has gone by since a crest was here.
    vec2 arrow = swell.rg * 2. - 1.;
    float held = smoothstep(.25, .75, length(arrow));                             // from far away all crests run together
    float since = fract(moment.x - atan(arrow.y, arrow.x) / 6.2832 + (fine.r - .5) * .16 + (broad.a - .5) * .7);
    float shoal = open * smoothstep(210., 40., shore);                            // it gets steeper as the sea gets shallow
    float breaks = mix(26., 92., smoothstep(.25, .75, broad.g)) + (fine.b - .5) * 8.;
    float surf = open * held * smoothstep(breaks * 1.15, breaks * .7, shore);

    // It runs up the beach, and back again.
    float beach = open * smoothstep(.25, .6, cover.b) * (1. - town);
    float up = since < .3 ? sin(since * 5.236) : cos((since - .3) * 2.244);
    float rough = (fine.r - .5) * .9 * (1. - town), most = beach * (3.2 + 5. * fine.g), run = most * up;
    float blur = .25 + fwidth(water);
    wet = smoothstep(-blur, blur, water + rough + run) * over;
    float damp = smoothstep(-most - 1.5, -most * .6, water + rough) * beach * over;
    colour *= 1. - .45 * damp;
    roughly = mix(roughly, .3, damp * .8);
    shine = max(shine, damp);
    if (wet < .004) return;

    // Small waves, which the wind makes.
    vec3 one = small(spot, vec2(.83, .56), 90., moment.y), two = small(spot, vec2(.35, .94), 37., moment.z);
    float gusts = mix(.55 + .9 * smoothstep(.3, .7, broad.b), .9 + .2 * broad.b, salt);
    vec2 slope = (one.rg * .6 + two.rg * .4) * mix(.022, mix(.055, .095, open), salt) * gusts;
    if (salt > .01) {
      vec2 ahead = vec2(turned(arrow, whole(swells, spot + vec2(9., 0.)).rg * 2. - 1.), turned(arrow, whole(swells, spot + vec2(0., 9.)).rg * 2. - 1.));
      float steep = mix(.018, mix(.055, .15, shoal), open) * held * salt * (.3 + 1.2 * broad.r);
      slope -= ahead / max(length(ahead), .05) * sin(since * 6.2832) * steep;
    }

    // Light goes some way into it. Close to a beach the ground shines through.
    float deep = mix(max(water, 0.) * .11, shore * .035, salt) + .12;
    vec3 through = exp(-vec3(.62, .22, .24) * 2. * deep) * (1. - smoothstep(.15, .85, cover.r) * (1. - open) * salt);
    vec3 body = tone.rgb * mix(mix(vec3(1.15, 1., .7), vec3(.72, 1.15, 1.3), smoothstep(.25, .75, fine.g * .4 + broad.r * .6)), vec3(.94 + .12 * broad.r), salt);
    body = mix(body, mix(vec3(.05, .055, .018), vec3(.27, .24, .15), salt), through * mix(.75, 1., salt));
    float face = smoothstep(.72, .97, since) * held;                              // the steep front of a wave, with light behind it
    body = mix(body, body * vec3(.55, .78, .74) + vec3(0., .012, .010), face * shoal);

    // Foam: white where the wave falls over, then lace that it leaves behind, and milky water under both.
    float lace = mix(small(spot, vec2(.6, -.8), 71., 0.).b, two.b, .35), edge = pixel / 34., soft = .16 + .4 * smoothstep(.5, 5., pixel);
    float roll = surf * smoothstep(0., .035 + edge, since) * exp(-since * 7.5);
    float much = surf * (.46 * exp(-since * 2.5) + .07);
    much = max(much, beach * smoothstep(1.5, .2, abs(water + rough + run - .7)) * (.85 - .5 * smoothstep(.3, 1., since)));
    much = max(much, open * (1. - beach) * smoothstep(9., 1., shore) * (.25 + .75 * exp(-since * 3.)));       // against rocks
    float foam = smoothstep(1. - much - soft, 1. - much + soft, lace + .08) * smoothstep(0., .25, much);
    foam = max(foam, roll * smoothstep(-.1, .45, lace + roll - .45));
    foam = max(foam, smoothstep(.94, 1., one.b) * open * smoothstep(.45, .8, broad.b) * smoothstep(.25, .75, two.b) * .7);      // and now and then out at sea
    foam *= smoothstep(-.4, .6, water + rough + run);
    body = mix(body, vec3(.30, .43, .39), surf * (.06 + .34 * exp(-since * 2.)) * (1. - foam));
    body = mix(body, vec3(.93, .96, .95), foam);
    colour = mix(colour, body, wet);
    roughly = mix(roughly, mix(mix(.07, .1, salt) + mix(.1, .2, salt) * smoothstep(.3, 5., pixel) * gusts, .85, foam), wet);
    lean = mix(lean, slope * (1. - .5 * foam), wet);
    shine = max(shine, wet);
    glassy = wet * (1. - foam);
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

  float over = 1. - smoothstep(-.3, .3, street);              // a street on a bridge stays dry
  east = dFdx(spot); north = dFdy(spot);
  wet = 0.; shine = 0.; glassy = 0.;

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
  float total = 1e-5;
  bool under = water > 2. && over > .99;                     // only water here
  for (int i = 0; i < 8; i++) {
    if (part[i] < .02 || under) continue;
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

  if (water > -11.) flood(colour, spot, water, over, town, cover, fine, broad);
  diffuseColor.rgb = colour;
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
      .replace("#include <lights_physical_fragment>", "#include <lights_physical_fragment>\nmaterial.specularColor = material.specularColorBlended = mix(vec3(.012), vec3(.022), shine);")     // dry earth and grass do not shine
      .replace("#include <lights_fragment_maps>", `#include <lights_fragment_maps>\nif (glassy * mirrored > 0.) { vec4 seen = reflection(water) * glassy * mirrored; radiance = radiance * (1. - seen.a) + seen.rgb * ${VIVID.toFixed(2)}; reflectedLight.directDiffuse *= 1. - .6 * seen.a; }`)
      .replace("#include <normal_fragment_maps>", "normal = normalize(normal + (viewMatrix * vec4(lean.x, 0., -lean.y, 0.)).xyz);");
  };
  return m;
}

// --- the land ----------------------------------------------------------------------------------
export class Land {
  group = new THREE.Group();
  #squares = new Map(); #about; #shared; #whole; #dry; #edges = new Map(); #pools = []; #waters = [];

  /* about: the city as the page describes it. mirror: what its water reflects. */
  static async load(about, mirror) {
    const land = new Land(), bytes = fetch(about.heightsFile).then((r) => r.arrayBuffer());
    const [{ scene }, kinds, reliefs, streets, waters, covers, swells, tones, waves] = await Promise.all([new GLTFLoader().loadAsync(about.rim), layers(about.kinds, true), layers(about.reliefs), field(about.whole.streets, true), field(about.whole.water, true), field(about.whole.cover), field(about.whole.swell), field(about.whole.tones), tiling(about.waves)]);
    const half = 6144;
    land.#about = about;
    tones.colorSpace = THREE.SRGBColorSpace;
    scene.traverse((o) => o.isMesh && land.#edges.set(o.material.name, o.geometry));
    land.heights = new Heights(about.heights, await bytes);
    land.#shared = { ...mirror.shared, kinds: { value: kinds }, reliefs: { value: reliefs }, blotches: { value: blotches() }, sizes: { value: about.layers },
      swells: { value: swells }, tones: { value: tones }, waves: { value: waves }, moment: { value: new THREE.Vector3() }, wholeFrame: { value: new THREE.Vector4(-half, half, half * 2, 1) } };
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
      for (let j = 0; j < cells; j += PATCH) for (let i = 0; i < cells; i += PATCH) this.#findPool(c * cells + i, r * cells + j, PATCH);
      this.group.add(mesh);
      this.#squares.set(name, { mesh, own, fine, coarse });
    }
  }

  /* Remembers where there is water in this patch, and where it is at least two steps wide: where no land is above the sea. */
  #findPool(column, row, cells) {
    const { step, count, half, values } = this.heights, pool = new THREE.Box3(), any = new THREE.Box3();
    const wide = (k) => !values[k] && !values[k - 1] && !values[k + 1] && !values[k - count] && !values[k + count];
    for (let j = row; j <= row + cells; j++) for (let i = column; i <= column + cells; i++) {
      const k = j * count + i, spot = new THREE.Vector3(i * step - half, 0, half - j * step);
      if (values[k] || !this.heights.near(i, j)) continue;
      any.expandByPoint(spot);
      if (wide(k)) pool.expandByPoint(spot);
    }
    if (!any.isEmpty()) this.#waters.push(any.expandByScalar(step));
    if (!pool.isEmpty()) this.#pools.push(pool.expandByScalar(step));
  }

  /* Moves the water on to this moment, in seconds. */
  flow(time) {
    this.#shared.moment.value.set(time / SWELL % 1, time * WIND[0] / 90 % 1, time * WIND[1] / 37 % 1);
  }

  /* Is there water on screen that is wide enough to see it move? */
  flows(camera) { return this.#sees(camera, this.#pools); }

  /* Is there any water on screen? */
  shines(camera) { return this.#sees(camera, this.#waters); }

  #sees(camera, boxes) {
    const seen = new THREE.Frustum().setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse), camera.coordinateSystem, camera.reversedDepth);
    return boxes.some((box) => seen.intersectsBox(box));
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

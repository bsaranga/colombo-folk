/* WGS84 <-> world coordinates. Same constants as scripts/geo_transform.py.

   const p = createProjection(originE, originN, turned);   // turned: seen from the larboard side
   p.toWorld(lat, lon)  -> { x, y }       where to draw something
   p.toWgs84(x, y)      -> { lat, lon }   what a map position means
   p.ground                               the same by way of metres on the ground, for measuring
*/
export function createProjection(originE, originN, turned = false) {
  const TURN = turned ? -1 : 1;                  // half a turn of the city under the same camera
  const RAD = Math.PI / 180;
  const CAMERA = 45;                             // degrees above the horizon
  const ACROSS = Math.sqrt(0.75);
  const UP = ACROSS * Math.sin(CAMERA * RAD);

  // WGS84 ellipsoid and UTM zone 44N (EPSG:32644)
  const A = 6378137;
  const F = 1 / 298.257223563;
  const E2 = 2 * F - F * F;
  const E4 = E2 * E2;
  const E6 = E4 * E2;
  const EP2 = E2 / (1 - E2);
  const K0 = 0.9996;
  const LON0 = 81;
  const FALSE_EASTING = 500000;

  function toUtm(lat, lon) {
    const phi = lat * RAD;
    const sin = Math.sin(phi), cos = Math.cos(phi), tan = Math.tan(phi);
    const n = A / Math.sqrt(1 - E2 * sin * sin);
    const t = tan * tan;
    const c = EP2 * cos * cos;
    const a = (lon - LON0) * RAD * cos;
    const m = A * (
      (1 - E2 / 4 - (3 * E4) / 64 - (5 * E6) / 256) * phi
      - ((3 * E2) / 8 + (3 * E4) / 32 + (45 * E6) / 1024) * Math.sin(2 * phi)
      + ((15 * E4) / 256 + (45 * E6) / 1024) * Math.sin(4 * phi)
      - ((35 * E6) / 3072) * Math.sin(6 * phi));
    return {
      e: FALSE_EASTING + K0 * n * (a + ((1 - t + c) * a ** 3) / 6
        + ((5 - 18 * t + t * t + 72 * c - 58 * EP2) * a ** 5) / 120),
      n: K0 * (m + n * tan * (a ** 2 / 2 + ((5 - t + 9 * c + 4 * c * c) * a ** 4) / 24
        + ((61 - 58 * t + t * t + 600 * c - 330 * EP2) * a ** 6) / 720)),
    };
  }

  function fromUtm(easting, northing) {
    const mu = northing / K0 / (A * (1 - E2 / 4 - (3 * E4) / 64 - (5 * E6) / 256));
    const e1 = (1 - Math.sqrt(1 - E2)) / (1 + Math.sqrt(1 - E2));
    const phi = mu
      + ((3 * e1) / 2 - (27 * e1 ** 3) / 32) * Math.sin(2 * mu)
      + ((21 * e1 ** 2) / 16 - (55 * e1 ** 4) / 32) * Math.sin(4 * mu)
      + ((151 * e1 ** 3) / 96) * Math.sin(6 * mu);
    const sin = Math.sin(phi), cos = Math.cos(phi), tan = Math.tan(phi);
    const n = A / Math.sqrt(1 - E2 * sin * sin);
    const r = (A * (1 - E2)) / (1 - E2 * sin * sin) ** 1.5;
    const t = tan * tan;
    const c = EP2 * cos * cos;
    const d = (easting - FALSE_EASTING) / (n * K0);
    const lat = phi - ((n * tan) / r) * (d ** 2 / 2
      - ((5 + 3 * t + 10 * c - 4 * c * c - 9 * EP2) * d ** 4) / 24
      + ((61 + 90 * t + 298 * c + 45 * t * t - 252 * EP2 - 3 * c * c) * d ** 6) / 720);
    const lon = (d - ((1 + 2 * t + c) * d ** 3) / 6
      + ((5 - 2 * c + 28 * t - 3 * c * c + 8 * EP2 + 24 * t * t) * d ** 5) / 120) / cos;
    return { lat: lat / RAD, lon: lon / RAD + LON0 };
  }

  const ground = {
    /** Metres from the map origin, east and north, whichever side the map is seen from. */
    fromWorld: (x, y) => ({ e: (TURN * (x / ACROSS - y / UP)) / 2, n: (TURN * (-x / ACROSS - y / UP)) / 2 }),
    toWorld: ({ e, n }) => ({ x: TURN * (e - n) * ACROSS, y: -TURN * (e + n) * UP }),
    fromWgs84(lat, lon) { const utm = toUtm(lat, lon); return { e: utm.e - originE, n: utm.n - originN }; },
    toWgs84: ({ e, n }) => fromUtm(e + originE, n + originN),
  };
  return {
    ground,
    rise: Math.sqrt(1.5) * Math.cos(CAMERA * RAD),   // how far up one metre of height is drawn
    toWorld: (lat, lon) => ground.toWorld(ground.fromWgs84(lat, lon)),
    toWgs84: (x, y) => ground.toWgs84(ground.fromWorld(x, y)),
  };
}

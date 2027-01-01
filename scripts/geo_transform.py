"""Geographic transforms for the Colombo map.

    WGS84 (lat, lon)
        -> UTM zone 44N, EPSG:32644 (E, N)          metres
        -> ground (e, n) = (E - E0, N - N0)         metres from the map origin
        -> world (x, y)                             on screen, y grows downward

    x =  (e - n) * ACROSS        e = ( x / ACROSS - y / UP) / 2
    y = -(e + n) * UP            n = (-x / ACROSS - y / UP) / 2

The camera looks down at CAMERA degrees, without perspective. A point h metres above
the ground is drawn h * RISE higher. There are two sides to look from (SIDES):

    starboard   from the coast, looking north-east
    larboard    from inland, looking south-west

Seen from the larboard side, the formulas above get (-e, -n) instead of (e, n): the city
is turned half way round under the same camera.

web/wwwroot/js/studio/projection.js and web/World/Projection.cs hold the same constants:
change all three together, then rerun generate-map.py and redraw the building
pictures, which are only right for one camera angle.

The UTM formulas are the Snyder / USGS series, accurate to well under a
metre in this area.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

# --- WGS84 ellipsoid -------------------------------------------------------
WGS84_A = 6378137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = 2.0 * WGS84_F - WGS84_F * WGS84_F
WGS84_EP2 = WGS84_E2 / (1.0 - WGS84_E2)

# UTM zone 44N (EPSG:32644): central meridian 81E, k0=0.9996
UTM44_LON0 = 81.0
UTM44_K0 = 0.9996
UTM44_FE = 500000.0  # false easting
UTM44_FN = 0.0       # false northing (northern hemisphere)

# --- Camera ----------------------------------------------------------------
CAMERA = 45.0                                    # degrees above the horizon
ACROSS = math.sqrt(0.75)                         # sets the scale of world units
UP = ACROSS * math.sin(math.radians(CAMERA))
RISE = math.sqrt(1.5) * math.cos(math.radians(CAMERA))
SIDES = {"starboard": 1, "larboard": -1}         # what to multiply e and n by


def wgs84_to_utm44(lat: float, lon: float) -> tuple[float, float]:
    """WGS84 lat/lon (degrees) -> (easting, northing) in EPSG:32644 metres."""
    phi = math.radians(lat)
    lam = math.radians(lon)
    lam0 = math.radians(UTM44_LON0)

    sin_phi = math.sin(phi)
    cos_phi = math.cos(phi)
    tan_phi = math.tan(phi)

    n = WGS84_A / math.sqrt(1.0 - WGS84_E2 * sin_phi * sin_phi)
    t = tan_phi * tan_phi
    c = WGS84_EP2 * cos_phi * cos_phi
    a_cos = (lam - lam0) * cos_phi

    e2 = WGS84_E2
    e4 = e2 * e2
    e6 = e4 * e2

    m = WGS84_A * (
        (1.0 - e2 / 4.0 - 3.0 * e4 / 64.0 - 5.0 * e6 / 256.0) * phi
        - (3.0 * e2 / 8.0 + 3.0 * e4 / 32.0 + 45.0 * e6 / 1024.0) * math.sin(2 * phi)
        + (15.0 * e4 / 256.0 + 45.0 * e6 / 1024.0) * math.sin(4 * phi)
        - (35.0 * e6 / 3072.0) * math.sin(6 * phi)
    )

    a2 = a_cos * a_cos
    a3 = a2 * a_cos
    a4 = a2 * a2
    a5 = a4 * a_cos
    a6 = a4 * a2

    easting = UTM44_K0 * n * (
        a_cos
        + (1.0 - t + c) * a3 / 6.0
        + (5.0 - 18.0 * t + t * t + 72.0 * c - 58.0 * WGS84_EP2) * a5 / 120.0
    ) + UTM44_FE

    northing = UTM44_K0 * (
        m
        + n
        * tan_phi
        * (
            a2 / 2.0
            + (5.0 - t + 9.0 * c + 4.0 * c * c) * a4 / 24.0
            + (61.0 - 58.0 * t + t * t + 600.0 * c - 330.0 * WGS84_EP2) * a6 / 720.0
        )
    ) + UTM44_FN

    return easting, northing


def utm44_to_wgs84(easting: float, northing: float) -> tuple[float, float]:
    """EPSG:32644 metres -> WGS84 (lat, lon) degrees. Inverse of wgs84_to_utm44."""
    x = easting - UTM44_FE
    y = northing - UTM44_FN

    e2 = WGS84_E2
    e4 = e2 * e2
    e6 = e4 * e2
    ep2 = WGS84_EP2

    m = y / UTM44_K0
    mu = m / (
        WGS84_A
        * (1.0 - e2 / 4.0 - 3.0 * e4 / 64.0 - 5.0 * e6 / 256.0)
    )

    e1 = (1.0 - math.sqrt(1.0 - e2)) / (1.0 + math.sqrt(1.0 - e2))
    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * e1**3 / 32.0) * math.sin(2 * mu)
        + (21.0 * e1 * e1 / 16.0 - 55.0 * e1**4 / 32.0) * math.sin(4 * mu)
        + (151.0 * e1**3 / 96.0) * math.sin(6 * mu)
    )

    sin_phi1 = math.sin(phi1)
    cos_phi1 = math.cos(phi1)
    tan_phi1 = math.tan(phi1)

    n1 = WGS84_A / math.sqrt(1.0 - e2 * sin_phi1 * sin_phi1)
    r1 = WGS84_A * (1.0 - e2) / (1.0 - e2 * sin_phi1 * sin_phi1) ** 1.5
    t1 = tan_phi1 * tan_phi1
    c1 = ep2 * cos_phi1 * cos_phi1
    d = x / (n1 * UTM44_K0)

    d2 = d * d
    d3 = d2 * d
    d4 = d2 * d2
    d5 = d4 * d
    d6 = d4 * d2

    lat = phi1 - (n1 * tan_phi1 / r1) * (
        d2 / 2.0
        - (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1 * c1 - 9.0 * ep2) * d4 / 24.0
        + (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1 * t1 - 252.0 * ep2 - 3.0 * c1 * c1)
        * d6
        / 720.0
    )

    lon = (
        d
        - (1.0 + 2.0 * t1 + c1) * d3 / 6.0
        + (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1 * c1 + 8.0 * ep2 + 24.0 * t1 * t1)
        * d5
        / 120.0
    ) / cos_phi1

    return math.degrees(lat), math.degrees(lon + math.radians(UTM44_LON0))


@dataclass(frozen=True)
class Frame:
    """The map's local frame: a UTM origin shared by every feature."""

    origin_e: float
    origin_n: float

    def ground(self, lon: float, lat: float) -> tuple[float, float]:
        easting, northing = wgs84_to_utm44(lat, lon)
        return easting - self.origin_e, northing - self.origin_n

    def wgs84(self, e: float, n: float) -> tuple[float, float]:
        return utm44_to_wgs84(e + self.origin_e, n + self.origin_n)


def ground_to_world(e: float, n: float) -> tuple[float, float]:
    return (e - n) * ACROSS, -(e + n) * UP


def world_to_ground(x: float, y: float) -> tuple[float, float]:
    return (x / ACROSS - y / UP) / 2, (-x / ACROSS - y / UP) / 2


# ground_to_world as an SVG matrix, so ground features can be stored in metres.
GROUND_MATRIX = f"matrix({ACROSS:.7f} {-UP:.7f} {-ACROSS:.7f} {-UP:.7f} 0 0)"

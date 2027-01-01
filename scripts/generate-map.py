#!/usr/bin/env python3
"""Draw the map from the extracted feature layers.

in:   data/region/playable-area.geojson, data/region/features/*.geojson,
      data/landmarks.json, web/Data/sprites.json (from prepare-sprites.py)
out:  web/wwwroot/map/<side>/<level>/<column>-<row>.svg   the ground, cut into tiles
      web/wwwroot/map/<side>/mini.svg                     the ground for the minimap
      web/Data/world.json   landmarks and suburbs, which the server renders, and the tiles

The map is drawn once for each side it can be seen from (geo_transform.SIDES). For the
larboard side everything is turned half way round as it is read, and then drawn by the
same code, so in here "south-west" always means "towards the viewer".

Ground features are written in metres and projected by one SVG matrix
(geo_transform.GROUND_MATRIX), so a 9 m road is a 9-unit stroke that
foreshortens correctly in every direction. Anything that stands up (trees,
landmarks, the slab edge) is written in world units.

Each level of detail has its own tiles (LEVELS), which overlap a little. Every path says
which layer it belongs to (data-z), and <map-ground> puts the same layer of all tiles together:
where two tiles overlap, one colour lies on the same colour and no seam can show.

Minimum widths are in web/wwwroot/css/ground.css, landmark and label styles in map.css.
"""
from __future__ import annotations

import json
import math
import re
import shutil
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import shapely
from shapely.affinity import rotate, scale, translate
from shapely.geometry import Point, box, shape
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from geo_transform import GROUND_MATRIX, RISE, SIDES, Frame, ground_to_world, wgs84_to_utm44, world_to_ground

ROOT = Path(__file__).resolve().parent.parent
REGION_DIR = ROOT / "data" / "region"
MAP = ROOT / "web" / "wwwroot" / "map"
WORLD = ROOT / "web" / "Data" / "world.json"
SPRITES = ROOT / "web" / "Data" / "sprites.json"

# Far to near. size: side of a tile in map units. until: the level is used down to this
# many metres per pixel. tolerance: how much shapes are simplified, in metres.
# smallest: areas below this many square metres are left out.
LEVELS = [
    {"size": 16000, "until": 6, "tolerance": 5, "smallest": 150, "digits": 0,
     "roads": {"trunk", "primary", "secondary", "tertiary", "local", "construction"}, "detail": 0},
    {"size": 4000, "until": 2, "tolerance": 1.2, "smallest": 16, "digits": 0,
     "roads": {"trunk", "primary", "secondary", "tertiary", "local", "construction", "service"}, "detail": 1},
    {"size": 1000, "until": 0, "tolerance": .15, "smallest": 0, "digits": 1,
     "roads": {"trunk", "primary", "secondary", "tertiary", "local", "construction", "service", "foot"}, "detail": 2},
]
MINI = {"tolerance": 25, "smallest": 9000, "digits": 0, "roads": {"trunk", "primary"}, "detail": 0}
OVERLAP = .005     # share of its size by which a tile reaches into the next ones

SLAB_DEPTH = 260   # metres of "board" shown under the region's front edge
CURB = 1.2         # metres of pavement on each side of a road

# class -> (draw order, default carriageway width, widest believable), in metres.
# Widths apply to one OSM way, so half of a dual carriageway.
ROADS = {
    "path": (0, 1.8, 3), "steps": (0, 2, 4), "footway": (0, 1.8, 4), "cycleway": (0, 2, 4),
    "track": (1, 3, 4), "service": (1, 3.5, 7), "pedestrian": (1, 4, 10),
    "construction": (1, 7, 14),
    "living_street": (2, 4, 7), "residential": (2, 5, 9), "unclassified": (2, 5.5, 9),
    "busway": (3, 6, 8),
    "tertiary": (3, 7, 14), "secondary": (4, 8, 16), "primary": (5, 9, 18),
    "trunk": (6, 10, 20), "motorway": (7, 10, 20),
}
LANE = 3.3
# Classes that share a stylesheet rule.
ROAD_GROUP = {
    "path": "foot", "steps": "foot", "footway": "foot", "cycleway": "foot",
    "track": "service", "service": "service", "pedestrian": "service",
    "living_street": "local", "residential": "local", "unclassified": "local",
    "busway": "tertiary", "motorway": "trunk",
}
WATERWAY_WIDTH = {"river": 25, "canal": 9, "stream": 4, "drain": 2.5, "ditch": 2}
GROUND_ORDER = ["bare", "paved", "park", "wood", "wetland", "sand", "pitch"]

# material -> roof, left (west) wall, right (south) wall
MATERIALS = {
    "white": ("#fbf7ec", "#e6dcc6", "#c4b69a"),
    "stone": ("#efe3cb", "#d6c4a1", "#b19c77"),
    "brick": ("#d98f6e", "#c06f50", "#97503a"),
    "glass": ("#d3e3e8", "#9fbecb", "#6d90a3"),
}


# --- input -----------------------------------------------------------------
def load(name):
    return json.loads((REGION_DIR / "features" / f"{name}.geojson").read_text())["features"]


def read_number(value):
    """First number in an OSM value such as '10', '10 m' or '5.5m'."""
    match = re.match(r"\s*(\d+(\.\d+)?)", value or "")
    return float(match.group(1)) if match else None


# --- path data ---------------------------------------------------------------
def num(v):
    return f"{v:.1f}".removesuffix(".0").replace("-0.", "-.").removeprefix("0") or "0"


def points(coords, close=False, digits=1):
    """Path data with relative moves, rounded without drift."""
    pts = [(round(x, digits), round(y, digits)) for x, y in coords]
    if close:
        pts = pts[:-1]
    out, (px, py) = [f"M{num(pts[0][0])} {num(pts[0][1])}l"], pts[0]
    for x, y in pts[1:]:
        if (x, y) != (px, py):
            out.append(f"{num(x - px)} {num(y - py)} ")
            px, py = x, y
    if len(out) == 1:
        out.append("0 0")
    return "".join(out).rstrip() + ("z" if close else "")


def parts(geom, kind):
    if geom.geom_type == kind:
        return [] if geom.is_empty else [geom]
    return [g for sub in getattr(geom, "geoms", []) for g in parts(sub, kind)]


def area_path(geom, digits=1):
    return "".join(points(r.coords, True, digits) for p in parts(geom, "Polygon") for r in (p.exterior, *p.interiors))


def line_path(geom, digits=1):
    return "".join(points(g.coords, digits=digits) for g in parts(geom, "LineString"))


# --- ground ------------------------------------------------------------------
class Ground:
    """Everything on the ground, read once, then drawn tile by tile.

    areas:  class -> polygon, in drawing order
    lines:  (class, style) -> lines, in drawing order"""

    def __init__(self, project, region, without=lambda tags: False):
        """without: says of a road's tags whether to leave it out."""
        self.region, self.without = region, without
        self.land = project(load("land")[0])
        water = load("water")
        self.sea = unary_union([project(f) for f in water if f["properties"]["kind"] == "sea"])
        self.inland = unary_union([project(f) for f in water if f["properties"]["kind"] == "inland"])
        self.cover = defaultdict(list)
        for f in load("ground"):
            self.cover[f["properties"]["kind"]].append(project(f))
        self.cover = {kind: unary_union(shapes) for kind, shapes in self.cover.items()}
        self.trees = [project(f) for f in load("trees")]
        self.streams = self._streams(project)
        self.rail = defaultdict(list)
        for f in load("rail"):
            self.rail["yard" if "service" in f["properties"] else "main"].append(project(f))
        self.plazas, self.roads = self._roads(project)
        self.slab = self._slab()

    def _streams(self, project):
        """Mapped water polygons are drawn at their true shape. Centre lines are only
        used where a canal or stream has no polygon."""
        streams, wet = defaultdict(list), self.inland.buffer(1)
        for f in load("waterways"):
            tags = f["properties"]
            width = read_number(tags.get("width")) or WATERWAY_WIDTH[tags["waterway"]]
            line = project(f).difference(wet).difference(self.sea)
            if not line.is_empty:
                streams[width].append(line)
        return streams

    def _roads(self, project):
        levels, plazas = defaultdict(lambda: defaultdict(list)), []
        for f in load("roads"):
            tags, geom = f["properties"], project(f)
            if self.without(tags):
                continue
            if parts(geom, "Polygon"):
                plazas.append(geom)
                continue
            kind = tags["highway"].removesuffix("_link")
            order, base, widest = ROADS[kind]
            if tags["highway"].endswith("_link"):
                base = 6
            bridge = tags.get("bridge", "no") != "no"
            level = max(1, int(read_number(tags.get("layer")) or 1)) if bridge else 0
            # Centre markings only make sense on a wide two-way road.
            two_way = tags.get("oneway") != "yes" and tags.get("junction") != "roundabout"
            width = road_width(tags, base, widest)
            marked = two_way and width >= 6.5 and order >= 3
            levels[level][order, ROAD_GROUP.get(kind, kind), width, marked].append(geom)
        return plazas, levels

    def _slab(self):
        """The front edge of the board: land shows earth, sea shows deep water."""
        quads, ring, near_land = [], orient(self.region).exterior, self.land.buffer(.5)
        for css, line in (("earth", ring.intersection(near_land)), ("deep", ring.difference(near_land))):
            for piece in parts(line, "LineString"):
                top = [ground_to_world(*c) for c in piece.coords]
                for (x0, y0), (x1, y1) in zip(top, top[1:]):
                    if x1 > x0:       # the ring runs anticlockwise, so other edges face away
                        quads.append((css, [(x0, y0), (x1, y1), (x1, y1 + SLAB_DEPTH * RISE), (x0, y0 + SLAB_DEPTH * RISE)]))
        return quads

    def at(self, level):
        return Drawing(self, level)


class Drawing:
    """The ground simplified for one level of detail."""

    def __init__(self, ground, level):
        self.ground, self.level = ground, level
        tolerance = level["tolerance"]

        def area(geom):
            geom = geom.simplify(tolerance)
            return shapely.MultiPolygon([p for p in parts(geom if geom.is_valid else geom.buffer(0), "Polygon") if p.area > level["smallest"]])

        land = ground.land
        # The sea reaches slightly under the land, so simplifying leaves no gap.
        self.areas = [("sea", area(ground.sea.buffer(tolerance)))]
        self.areas += [(name, area(land.buffer(reach, 4).intersection(ground.sea).simplify(1)))
                       for name, reach in (("shallow", 70), ("shore", 25))]
        self.areas.append(("land", area(land)))
        self.areas += [(kind, area(ground.cover[kind].intersection(land))) for kind in GROUND_ORDER if kind in ground.cover]
        inland = area(ground.inland)
        self.over = [("inland", inland), ("stone", area(ground.cover["stone"]))]

        lines = lambda geoms: Lines(geoms, tolerance)
        self.streams = [(css, width + (4 if css == "bank" else 0), lines(geoms))
                        for css in ("bank", "stream") for width, geoms in sorted(ground.streams.items())]
        self.streams.append(("bank", 3, Lines([p.boundary for p in inland.geoms], 0)))    # edge of lakes
        self.boundary = lines(parts(ground.region.boundary, "LineString"))
        self.rail = [(k, lines(g)) for k, g in sorted(ground.rail.items(), reverse=True) if k == "main" or level["detail"] == 2]
        self.plazas = unary_union(ground.plazas) if level["detail"] else None
        self.roads = {n: [(key, lines(geoms)) for key, geoms in sorted(groups.items()) if key[1] in level["roads"]]
                      for n, groups in sorted(ground.roads.items())}
        self.trees = shapely.STRtree(ground.trees) if level["detail"] == 2 else None

    def svg(self, own, overlap=0):
        """The contents of a tile, or None if nothing is there. own: the tile's square as
        x0, y0, x1, y1 in map units."""
        x0, y0, x1, y1 = bounds = own[0] - overlap, own[1] - overlap, own[2] + overlap, own[3] + overlap
        digits, detail = self.level["digits"], self.level["detail"]
        window = shapely.Polygon([world_to_ground(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])
        shapely.prepare(window)
        z, out = 0, []

        def layer(css, d, width=None):
            """Counts every layer, drawn or not, so numbers mean the same in all tiles."""
            nonlocal z
            z += 1
            if d:
                style = f' style="--w:{width:g}"' if width else ""
                out.append(f'<path data-z="{z}" class="{css}"{style} d="{d}"/>')

        for css in ("earth", "deep"):
            layer(css, "".join(points([*quad, quad[0]], True, digits) for kind, quad in self.ground.slab if kind == css and touches(quad, bounds)))
        standing, out = out, []

        for css, geom in self.areas:
            layer(css, area_path(geom.intersection(window), digits))
        for css, width, lines in self.streams:
            layer(css, lines.path(window, digits), width)
        for css, geom in self.over:
            layer(css, area_path(geom.intersection(window), digits))
        layer("boundary", self.boundary.path(window, digits))
        for _, lines in self.rail:
            d = lines.path(window, digits)
            layer("bed", d)
            if detail:
                layer("ties", d)
        if self.plazas is not None:
            layer("plaza", area_path(self.plazas.intersection(window), digits))
        # Curbs for a whole road level first, then surfaces from minor to major, so junctions
        # merge. Bridges repeat the same passes on top.
        for n, groups in self.roads.items():
            drawn = [(key, lines.path(window, digits)) for key, lines in groups]
            for css in ("curb", "road", "mark"):
                for (_, group, width, marked), d in drawn:
                    if css == "curb" and (not detail or group in ("foot", "construction")) or css == "mark" and (detail < 2 or not marked):
                        continue
                    size = {"curb": width + 2 * CURB, "road": width, "mark": None}[css]
                    layer(f'{css} {group}{" bridge" if n else ""}', d, size)
        lying, out = out, []

        if self.trees is not None:
            # A tree is a zero-length round-capped stroke, which is far cheaper than an element.
            # Each belongs to one tile, because shadows are see-through.
            found = (ground_to_world(p.x, p.y) for p in self.trees.geometries[self.trees.query(window, "intersects")])
            trees = sorted((t for t in found if own[0] <= t[0] < own[2] and own[1] <= t[1] < own[3]), key=lambda t: t[1])
            for css, rise in (("shade", 0), ("crown", 4), ("crown-top", 5.5)):
                layer(css, "".join(f"M{num(x)} {num(y - rise * RISE)}h0" for x, y in trees))
        if lying:
            lying = [f'<g transform="{GROUND_MATRIX}">', *lying, "</g>"]
        return "\n".join(standing + lying + out) or None


def touches(quad, bounds):
    xs, ys = zip(*quad)
    return min(xs) < bounds[2] and max(xs) > bounds[0] and min(ys) < bounds[3] and max(ys) > bounds[1]


class Lines:
    """Lines that can quickly be cut to a window."""

    def __init__(self, geoms, tolerance):
        self.tree = shapely.STRtree([g.simplify(tolerance) for geom in geoms for g in parts(geom, "LineString")])

    def path(self, window, digits):
        found = self.tree.geometries[self.tree.query(window, "intersects")]
        return "".join(line_path(g, digits) for g in shapely.intersection(found, window)) if len(found) else ""


def road_width(tags, base, widest):
    lanes, width = read_number(tags.get("lanes")), read_number(tags.get("width"))
    if width and width >= 1.5:
        size = width
    elif lanes and tags["highway"] != "service":
        size = lanes * LANE
    else:
        size = base
    return round(min(max(size, 1.5), widest) * 2) / 2


# --- landmarks -----------------------------------------------------------------
def polygon(pts, fill):
    return f'<path fill="{fill}" d="{points([*pts, pts[0]], True)}"/>'


def extrude(footprint, height, material):
    """Raise a ground footprint into a solid. Only walls facing the viewer
    (south and west) are drawn, back to front."""
    roof, left, right = MATERIALS[material]
    out, walls = [], []
    for poly in parts(footprint, "Polygon"):
        for ring in (orient(poly).exterior, *orient(poly).interiors):
            for a, b in zip(ring.coords, ring.coords[1:]):
                out_e, out_n = b[1] - a[1], a[0] - b[0]   # outward normal
                if out_e + out_n < 0:
                    walls.append((a[0] + a[1] + b[0] + b[1], a, b, left if out_e < out_n else right))
        for _, a, b, fill in sorted(walls, key=lambda w: -w[0]):
            (x0, y0), (x1, y1) = ground_to_world(*a), ground_to_world(*b)
            out.append(polygon([(x0, y0), (x1, y1), (x1, y1 - height * RISE), (x0, y0 - height * RISE)], fill))
            if height > 60:
                floors = "".join(f"M{num(x0)} {num(y0 - h * RISE)}L{num(x1)} {num(y1 - h * RISE)}" for h in range(12, int(height), 12))
                out.append(f'<path class="floors" d="{floors}"/>')
        d = "".join(points([(x, y - height * RISE) for x, y in (ground_to_world(*c) for c in r.coords)], True)
                    for r in (poly.exterior, *poly.interiors))
        out.append(f'<path fill="{roof}" fill-rule="evenodd" d="{d}"/>')
        walls = []
    return out


def dome(x, y, r, fill, shade):
    return [f'<path fill="{fill}" d="M{num(x - r)} {num(y)}a{r} {r * 1.1:g} 0 0 1 {2 * r} 0a{r} {r * .75:g} 0 0 1 {-2 * r} 0z"/>',
            f'<path fill="{shade}" d="M{num(x)} {num(y - r * 1.1)}a{r} {r * 1.1:g} 0 0 1 {r} {r * 1.1:g}a{r} {r * .75:g} 0 0 1 {-r} {r * .75:g}q{r * .5:g} {-r * .9:g} 0 {-r * 1.85:g}z"/>',
            f'<path fill="{shade}" d="M{num(x - 1)} {num(y - r)}h2l-1 {-r * .8:g}z"/>']


def topping(kind, lm, base, footprint):
    """Hand-drawn silhouettes for landmarks a plain block would not identify, drawn in
    metres: build_places squashes them to the camera angle."""
    y = -base
    if kind == "lotus":
        h = lm["top_height"]
        return [f'<path fill="#8fa88f" d="M-13 {y}L-7 {-h * .62:g}H0V{y + 6}z"/><path fill="#66806b" d="M0 {y + 6}V{-h * .62:g}H7L13 {y}z"/>',
                f'<path fill="#5f9a68" d="M-7 {-h * .58:g}Q-30 {-h * .64:g} -31 {-h * .7:g}H31Q30 {-h * .64:g} 7 {-h * .58:g}z"/>',
                f'<path fill="#b0528f" d="M-31 {-h * .69:g}Q-34 {-h * .78:g} -22 {-h * .84:g}L-14 {-h * .79:g}L0 {-h * .87:g}L14 {-h * .79:g}L22 {-h * .84:g}Q34 {-h * .78:g} 31 {-h * .69:g}Q0 {-h * .65:g} -31 {-h * .69:g}z"/>',
                f'<path fill="#d884b8" d="M-13 {-h * .67:g}Q-19 {-h * .77:g} 0 {-h * .87:g}Q19 {-h * .77:g} 13 {-h * .67:g}z"/>',
                f'<path fill="#e9e4da" d="M-2.5 {-h * .85:g}L-.8 {-h}H.8L2.5 {-h * .85:g}z"/>']
    if kind == "lighthouse":
        h = lm["top_height"]
        return [f'<path fill="#fdfaf2" d="M-4 {y}L-2.600 {-h + 6}H0V{y + 2}z"/><path fill="#d5ccb8" d="M0 {y + 2}V{-h + 6}H2.600L4 {y}z"/>',
                f'<path fill="#3f4a50" d="M-3.200 {-h + 6}h6.400v-1.200h-6.400z"/><path fill="#f3cf6a" d="M-1.800 {-h + 4.800}h3.600v-3h-3.600z"/><path fill="#b5483a" d="M-2.400 {-h + 1.800}h4.800l-2.400 -3z"/>']
    if kind == "dome":
        return dome(0, y, 13, "#fffdf6", "#d9cfb8")
    if kind == "hall":
        # Kandyan-style double-pitched roof over the open pavilion.
        ridge = footprint.minimum_rotated_rectangle.buffer(0).centroid
        rect = list(footprint.minimum_rotated_rectangle.exterior.coords)[:4]
        eaves = [ground_to_world(*c) for c in rect]
        eaves = [(px, py / RISE + y) for px, py in eaves]
        cx, cy = ground_to_world(ridge.x, ridge.y)
        cy /= RISE
        top = [(cx + (px - cx) * .3, cy + y + (py - y - cy) * .3 - 13) for px, py in eaves]
        faces = []
        for i in range(4):
            a, b, c, d = eaves[i], eaves[(i + 1) % 4], top[(i + 1) % 4], top[i]
            mid = (a[0] + b[0]) / 2 - cx
            faces.append(((a[1] + b[1]) / 2, polygon([a, b, c, d], "#b56a4b" if mid < 0 else "#8f4d37")))
        return [f for _, f in sorted(faces)] + [polygon(top, "#cf8361")]
    if kind == "minarets":
        out = []
        for x, dy, h in ((-16, 0, 26), (14, -3, 26), (0, 5, 36)):
            out.append(f'<path fill="#f0e2cf" d="M{x - 3} {y + dy}v{-h}h3v{h + 2}z"/><path fill="#a94b3d" d="M{x} {y + dy + 2}v{-h - 2}h3v{h}z"/>')
            out += dome(x, y + dy - h, 4, "#e58d78", "#a94b3d")
        return out
    if kind == "spire":
        return [f'<path fill="#fffaf0" d="M-6 {y}v-18h6v21z"/><path fill="#cdbfa3" d="M0 {y + 3}v-21h6v18z"/>',
                f'<path fill="#c96f55" d="M-6 {y - 18}l6 -16v19z"/><path fill="#97503a" d="M0 {y - 15}v-19l6 16z"/>']
    raise ValueError(f"unknown top: {kind}")


def draw_bowl(footprint, height):
    """A stadium: stands around an open pitch."""
    pitch = scale(footprint, .66, .66, origin="centroid")
    rim = extrude(footprint.difference(pitch), height, "stone")
    return [f'<path fill="#86b566" d="{points([ground_to_world(*p) for p in pitch.exterior.coords], True)}"/>', *rim]


def picture(name, sprite, at=(0, 0)):
    """A landmark shown as a painted picture, centred on its footprint. Returns where the
    picture goes and the plot it stands on, which is empty if it was drawn on the footprint."""
    half_depth, half_front = sprite["depth"] / 2, sprite["frontage"] / 2
    plot = rotate(box(-half_depth, -half_front, half_depth, half_front), sprite["turn"], origin=(0, 0))
    front = rotate(Point(-half_depth, -half_front), sprite["turn"], origin=(0, 0))
    x, y = ground_to_world(front.x + at[0], front.y + at[1])
    return {"sprite": name, "x": round(x - sprite["frontX"], 2), "y": round(y - sprite["frontY"], 2)}, plot


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def landmarks(project):
    """Each landmark with the footprint and description of its parts, and its middle."""
    footprints = {f["id"]: project(f) for f in load("footprints")}
    for lm in json.loads((ROOT / "data" / "landmarks.json").read_text()):
        shapes = [(footprints[p["osm"]].simplify(0.8), p) for p in lm["parts"]]
        yield lm, shapes, unary_union([g for g, _ in shapes]).centroid


def describe_places(project, frame):
    """What is true of a landmark from any side."""
    places = []
    for lm, _, anchor in landmarks(project):
        lat, lon = frame.wgs84(anchor.x, anchor.y)
        places.append({
            "slug": slug(lm["name"]), "name": lm["name"], "about": lm["about"],
            "lat": round(lat, 6), "lon": round(lon, 6),
            "east": round(anchor.x, 1), "north": round(anchor.y, 1),
        })
    return places


def draw_places(project, sprites):
    """How each landmark looks from one side. sprites: the pictures painted for that side.
    A landmark without one is drawn as a plain block."""
    places = []
    for lm, shapes, anchor in landmarks(project):
        local = [(translate(g, -anchor.x, -anchor.y), p) for g, p in shapes]
        # Far parts first. The first part is a podium the others may stand on.
        podium, rest = local[:1], sorted(local[1:], key=lambda s: -(s[0].centroid.x + s[0].centroid.y))
        body = []
        for geom, part in podium + rest:
            if lm.get("top") == "bowl":
                body += draw_bowl(max(parts(geom, "Polygon"), key=lambda p: p.area), part["height"])
            else:
                body += extrude(geom, part["height"], part["material"])
        if lm.get("top") not in (None, "bowl"):
            body += [f'<g transform="scale(1 {RISE:.4f})">', *topping(lm["top"], lm, local[0][1]["height"], local[0][0]), "</g>"]

        whole = unary_union([g for g, _ in local])
        lowest, pictures = -math.inf, []
        if lm.get("picture") in sprites:
            sprite = sprites[lm["picture"]]
            image, plot = picture(lm["picture"], sprite)
            body, pictures = [], [image]
            whole = plot if plot.area else whole
            lowest = sprite["height"] - sprite["frontY"] if not plot.area else lowest
        elif all(p.get("picture") in sprites for p in lm["parts"]):           # one picture per part, far ones first
            body = []
            for geom, part in sorted(local, key=lambda s: -(s[0].centroid.x + s[0].centroid.y)):
                pictures.append(picture(part["picture"], sprites[part["picture"]], (geom.centroid.x, geom.centroid.y))[0])
        xs, ys = zip(*(ground_to_world(*c) for c in whole.envelope.exterior.coords))
        tall = max([p["height"] for _, p in local] + [lm.get("top_height", 0)])
        size = max(max(xs) - min(xs), tall * RISE)
        x, y = ground_to_world(anchor.x, anchor.y)
        places.append({
            "slug": slug(lm["name"]),
            "x": round(x, 1), "y": round(y, 1),
            "grow": round(lm["min_px"] / size, 4),   # sprite scale per metre-per-pixel
            "drop": round(max(*ys, lowest)),                  # how far below the anchor the label goes
            "radius": round(max(whole.hausdorff_distance(Point(0, 0)), 8)),
            "pictures": pictures,
            "block": "".join(body),                  # drawn when there is no picture
        })
    return sorted(places, key=lambda p: p["y"])      # far to near, which is drawing order


def fallback_style():
    """ground.css with the "day" colours filled in, for a tile opened as a plain image."""
    settings = json.loads((ROOT / "web" / "appsettings.json").read_text())
    day = settings["Map"]["Schemes"]["day"]["Colours"]
    css = re.sub(r"var\(--map-([a-z-]+)\)", lambda m: day[m[1]], (ROOT / "web" / "wwwroot" / "css" / "ground.css").read_text())
    css = re.sub(r"/\*.*?\*/\n?", "", css, flags=re.S)      # comments may hold a "<", which SVG does not allow
    return f"<style>:root {{ --mpp: 12; }}\n{css}</style>\n"


def write_svg(path, bounds, body, style=""):
    x0, y0, x1, y1 = bounds
    at = f"{x0:g} {y0:g} {x1 - x0:g} {y1 - y0:g}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" class="ground" viewBox="{at}">'
                    "<!-- Generated by scripts/generate-map.py. Map data (c) OpenStreetMap contributors, ODbL. -->\n"
                    f"{style}{body}\n</svg>\n")


def write_tiles(folder, ground, bounds):
    """Returns the levels for world.json."""
    x0, y0, width, height = bounds
    levels = []
    for n, level in enumerate(LEVELS):
        drawing, size, names, total = ground.at(level), level["size"], [], 0
        for column in range(math.ceil(width / size)):
            for row in range(math.ceil(height / size)):
                left, top = x0 + column * size, y0 + row * size
                tile = (left, top, left + size, top + size)
                if n == 0:
                    tile = (x0, y0, x0 + width, y0 + height)
                if body := drawing.svg(tile, size * OVERLAP):
                    path = folder / str(n) / f"{column}-{row}.svg"
                    write_svg(path, tile, body, fallback_style() if n == 0 else "")
                    names.append(path.stem)
                    total += path.stat().st_size
        levels.append({"size": size, "until": level["until"], "tiles": names})
        print(f"{folder.name} level {n}: {len(names)} tiles, {total / 1024:.0f} KiB")
    whole = (x0, y0, x0 + width, y0 + height)
    write_svg(folder / "mini.svg", whole, ground.at(MINI).svg(whole))
    print(f"{folder.name} minimap: {(folder / 'mini.svg').stat().st_size / 1024:.0f} KiB")
    return levels


def survey(turn=1):
    """The frame, the region and a function that reads a feature into metres, turned."""
    region_wgs84 = shape(json.loads((REGION_DIR / "playable-area.geojson").read_text())["geometry"])
    utm = [wgs84_to_utm44(lat, lon) for lon, lat in region_wgs84.exterior.coords]
    es, ns = zip(*utm)
    frame = Frame(round((min(es) + max(es)) / 2), round((min(ns) + max(ns)) / 2))

    def to_ground(geom):
        return shapely.transform(geom, lambda coords: [[turn * v for v in frame.ground(lon, lat)] for lon, lat in coords])

    def project(feature):
        geom = to_ground(shape(feature["geometry"]))
        return geom if geom.is_valid else geom.buffer(0)

    return frame, to_ground(region_wgs84), project


def draw_side(side):
    """Draws the map from one side. Returns its part of world.json."""
    _, region, project = survey(SIDES[side])
    corners = [ground_to_world(*c) for c in region.exterior.coords]
    x0, x1 = min(x for x, _ in corners), max(x for x, _ in corners)
    y0, y1 = min(y for _, y in corners), max(y for _, y in corners) + SLAB_DEPTH * RISE
    taken = {lm["name"] for lm in json.loads((ROOT / "data" / "landmarks.json").read_text())}   # "Town Hall" is also a suburb
    suburbs = []
    for f in load("places"):
        x, y = ground_to_world(*project(f).coords[0])
        if f["properties"]["name"] not in taken:
            suburbs.append({"name": f["properties"]["name"], "x": round(x, 1), "y": round(y, 1)})

    bounds = [round(v) for v in (x0, y0, x1 - x0, y1 - y0)]
    return {
        "bounds": bounds,
        "levels": write_tiles(MAP / side, Ground(project, region), bounds),
        "places": draw_places(project, json.loads(SPRITES.read_text())[side]),
        "suburbs": suburbs,
    }


def main():
    frame, _, project = survey()
    if MAP.exists():
        shutil.rmtree(MAP)      # everything in it is made here
    with ProcessPoolExecutor(len(SIDES)) as pool:
        sides = dict(zip(SIDES, pool.map(draw_side, SIDES)))
    WORLD.write_text(json.dumps({
        "originE": frame.origin_e, "originN": frame.origin_n,
        "places": describe_places(project, frame), "sides": sides,
    }, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {WORLD.relative_to(ROOT)} ({WORLD.stat().st_size / 1024:.0f} KiB)")


if __name__ == "__main__":
    main()

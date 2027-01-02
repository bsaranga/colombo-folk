#!/usr/bin/env python3
"""Draw the map from the extracted feature layers.

in:   data/region/playable-area.geojson, data/region/features/*.geojson,
      data/landmarks.json, data/suburbs.json
out:  web/wwwroot/map/<level>/<column>-<row>.svg   the ground, cut into tiles
      web/wwwroot/map/mini.svg                     the ground for the minimap
      web/Data/world.json   landmarks, suburbs and the list of tiles, for the server

The map is seen from straight above, north up. One unit is a metre: x is metres east of the
map origin and y metres south of it, because y points down in SVG.

Each level of detail has its own tiles (LEVELS), which overlap a little. Every path says
which layer it belongs to (data-z), and <map-ground> puts the same layer of all tiles together:
where two tiles overlap, one colour lies on the same colour and no seam can show.

Minimum widths are in web/wwwroot/css/ground.css, label styles in map.css. generate-city.py
and generate-land.py use this file too, to read the ground.
"""
from __future__ import annotations

import json
import math
import re
import shutil
from collections import defaultdict
from pathlib import Path

import shapely
from shapely.geometry import Point, box, shape
from shapely.ops import unary_union

from geo_transform import Frame, wgs84_to_utm44

ROOT = Path(__file__).resolve().parent.parent
REGION_DIR = ROOT / "data" / "region"
MAP = ROOT / "web" / "wwwroot" / "map"
WORLD = ROOT / "web" / "Data" / "world.json"
SUBURBS = ROOT / "data" / "suburbs.json"          # our own names for them, and their lore

# Far to near. size: side of a tile in metres. until: the level is used down to this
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
    """Path data with relative moves, rounded without drift. coords are metres east and north."""
    pts = [(round(e, digits), round(-n, digits)) for e, n in coords]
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
        self.river = unary_union([project(f) for f in water if f["properties"].get("water") == "river" and "name" not in f["properties"]])      # part of the inland water; one with a name belongs to a lake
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

    def svg(self, own, overlap=0):
        """The contents of a tile, or None if nothing is there. own: the tile's square as
        x0, y0, x1, y1 in map units."""
        digits, detail = self.level["digits"], self.level["detail"]
        window = box(own[0] - overlap, -own[3] - overlap, own[2] + overlap, -own[1] + overlap)      # north is up
        shapely.prepare(window)
        z, out = 0, []

        def layer(css, d, width=None):
            """Counts every layer, drawn or not, so numbers mean the same in all tiles."""
            nonlocal z
            z += 1
            if d:
                style = f' style="--w:{width:g}"' if width else ""
                out.append(f'<path data-z="{z}" class="{css}"{style} d="{d}"/>')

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
        return "\n".join(out) or None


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
def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def landmarks(project):
    """Each landmark with the footprint and description of its parts, and its middle."""
    footprints = {f["id"]: project(f) for f in load("footprints")}
    for lm in json.loads((ROOT / "data" / "landmarks.json").read_text()):
        shapes = [(footprints[p["osm"]].simplify(0.8), p) for p in lm["parts"]]
        yield lm, shapes, unary_union([g for g, _ in shapes]).centroid


def describe_places(project, frame):
    places = []
    for lm, shapes, middle in landmarks(project):
        lat, lon = frame.wgs84(middle.x, middle.y)
        places.append({
            "slug": slug(lm["name"]), "name": lm["name"], "about": lm["about"],
            "lat": round(lat, 6), "lon": round(lon, 6),
            "east": round(middle.x, 1), "north": round(middle.y, 1),
            "radius": round(max(unary_union([g for g, _ in shapes]).hausdorff_distance(middle), 8)),
        })
    return places


def describe_suburbs(frame):
    suburbs = []
    for s in json.loads(SUBURBS.read_text()):
        east, north = frame.ground(*s["at"][::-1])
        suburbs.append({**{k: s[k] for k in ("name", "district", "knownFor")}, "east": round(east, 1), "north": round(north, 1)})
    return suburbs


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


def write_tiles(ground, bounds):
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
                    path = MAP / str(n) / f"{column}-{row}.svg"
                    write_svg(path, tile, body, fallback_style() if n == 0 else "")
                    names.append(path.stem)
                    total += path.stat().st_size
        levels.append({"size": size, "until": level["until"], "tiles": names})
        print(f"level {n}: {len(names)} tiles, {total / 1024:.0f} KiB")
    whole = (x0, y0, x0 + width, y0 + height)
    write_svg(MAP / "mini.svg", whole, ground.at(MINI).svg(whole))
    print(f"minimap: {(MAP / 'mini.svg').stat().st_size / 1024:.0f} KiB")
    return levels


def survey():
    """The frame, the region and a function that reads a feature into metres east and north."""
    region_wgs84 = shape(json.loads((REGION_DIR / "playable-area.geojson").read_text())["geometry"])
    utm = [wgs84_to_utm44(lat, lon) for lon, lat in region_wgs84.exterior.coords]
    es, ns = zip(*utm)
    frame = Frame(round((min(es) + max(es)) / 2), round((min(ns) + max(ns)) / 2))

    def to_ground(geom):
        return shapely.transform(geom, lambda coords: [frame.ground(lon, lat) for lon, lat in coords])

    def project(feature):
        geom = to_ground(shape(feature["geometry"]))
        return geom if geom.is_valid else geom.buffer(0)

    return frame, to_ground(region_wgs84), project


def main():
    frame, region, project = survey()
    if MAP.exists():
        shutil.rmtree(MAP)      # everything in it is made here
    west, south, east, north = (round(v) for v in region.bounds)
    bounds = [west, -north, east - west, north - south]
    WORLD.write_text(json.dumps({
        "originE": frame.origin_e, "originN": frame.origin_n,
        "bounds": bounds, "levels": write_tiles(Ground(project, region), bounds),
        "places": describe_places(project, frame), "suburbs": describe_suburbs(frame),
    }, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {WORLD.relative_to(ROOT)} ({WORLD.stat().st_size / 1024:.0f} KiB)")


if __name__ == "__main__":
    main()

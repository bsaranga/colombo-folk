#!/usr/bin/env python3
"""Draw the map from the extracted feature layers.

in:   data/region/playable-area.geojson, data/region/features/*.geojson,
      data/landmarks.json, web/Data/sprites.json (from prepare-sprites.py)
out:  web/wwwroot/map/geography.svg   the ground: static, cacheable artwork
      web/Data/world.json             landmarks and suburbs, which the server renders

Ground features are written in metres and projected by one SVG matrix
(geo_transform.GROUND_MATRIX), so a 9 m road is a 9-unit stroke that
foreshortens correctly in every direction. Anything that stands up (trees,
landmarks, the slab edge) is written in world units.

Minimum widths and zoom levels live in scripts/map-style.css, which is
embedded in the SVG. Landmark and label styles are in web/wwwroot/css/map.css.
"""
from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from pathlib import Path

import shapely
from shapely.affinity import rotate, scale, translate
from shapely.geometry import Point, box, shape
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from geo_transform import GROUND_MATRIX, RISE, Frame, ground_to_world, wgs84_to_utm44

ROOT = Path(__file__).resolve().parent.parent
REGION_DIR = ROOT / "data" / "region"
GEOGRAPHY = ROOT / "web" / "wwwroot" / "map" / "geography.svg"
WORLD = ROOT / "web" / "Data" / "world.json"
SPRITES = ROOT / "web" / "Data" / "sprites.json"

CELL = 1500        # metres; features are grouped by cell so off-screen ones are cheap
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


def points(coords, close=False):
    """Path data with relative moves, rounded to 10 cm without drift."""
    pts = [(round(x, 1), round(y, 1)) for x, y in coords]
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
        return [geom]
    return [g for sub in getattr(geom, "geoms", []) for g in parts(sub, kind)]


def area_path(geom):
    return "".join(points(r.coords, True) for p in parts(geom, "Polygon") for r in (p.exterior, *p.interiors))


def line_path(geom):
    return "".join(points(g.coords) for g in parts(geom, "LineString"))


def cell(geom):
    c = geom.centroid
    return math.floor(c.x / CELL), math.floor(c.y / CELL)


# --- ground ------------------------------------------------------------------
def draw_ground(project, land, water_features):
    out = []
    sea = unary_union([project(f) for f in water_features if f["properties"]["kind"] == "sea"])
    inland = unary_union([project(f) for f in water_features if f["properties"]["kind"] == "inland"])

    out.append(f'<path class="sea" d="{area_path(sea)}"/>')
    for name, reach in (("shallow", 70), ("shore", 25)):
        out.append(f'<path class="{name}" d="{area_path(land.buffer(reach, 4).intersection(sea).simplify(1))}"/>')
    out.append(f'<path class="land" d="{area_path(land)}"/>')

    by_kind = defaultdict(list)
    for f in load("ground"):
        by_kind[f["properties"]["kind"]].append(project(f))
    for kind in GROUND_ORDER:
        cover = unary_union(by_kind[kind]).intersection(land)
        out.append(f'<path class="{kind}" d="{area_path(cover)}"/>')

    # Mapped water polygons are drawn at their true shape. Centre lines are only
    # used where a canal or stream has no polygon.
    streams = defaultdict(list)
    for f in load("waterways"):
        tags = f["properties"]
        width = read_number(tags.get("width")) or WATERWAY_WIDTH[tags["waterway"]]
        line = project(f).difference(inland.buffer(1)).difference(sea)
        if not line.is_empty:
            streams[width].append(line)
    for css in ("bank", "stream"):
        for width, lines in sorted(streams.items()):
            size = width + (4 if css == "bank" else 0)
            out.append(f'<path class="{css}" style="--w:{size:g}" d="{"".join(map(line_path, lines))}"/>')
    out.append(f'<path class="inland" d="{area_path(inland)}"/>')
    out.append(f'<path class="stone" d="{area_path(unary_union(by_kind["stone"]))}"/>')
    return out


def road_width(tags, base, widest):
    lanes, width = read_number(tags.get("lanes")), read_number(tags.get("width"))
    if width and width >= 1.5:
        size = width
    elif lanes and tags["highway"] != "service":
        size = lanes * LANE
    else:
        size = base
    return round(min(max(size, 1.5), widest) * 2) / 2


def draw_roads(project):
    """Curbs for a whole level first, then surfaces from minor to major, so
    junctions merge. Bridges repeat the same passes on top."""
    levels = defaultdict(lambda: defaultdict(list))
    plazas = []
    for f in load("roads"):
        tags, geom = f["properties"], project(f)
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
        group = ROAD_GROUP.get(kind, kind)
        levels[level][order, group, width, marked].append(geom.simplify(0.15))

    out = [f'<path class="plaza" d="{"".join(map(area_path, plazas))}"/>']
    for level in sorted(levels):
        groups = sorted(levels[level].items())
        out.append(f'<g class="level{" bridge" if level else ""}">')
        for css in ("curb", "road", "mark"):
            for (_, group, width, marked), geoms in groups:
                if css == "mark" and not marked:
                    continue
                chunks = defaultdict(list)
                for geom in geoms:
                    chunks[cell(geom)].append(line_path(geom))
                size = width + 2 * CURB if css == "curb" else width
                style = "" if css == "mark" else f' style="--w:{size:g}"'
                out.append(f'<g class="{css} {group}"{style}>')
                out += [f'<path d="{"".join(d)}"/>' for d in chunks.values()]
                out.append("</g>")
        out.append("</g>")
    return out


def draw_rail(project):
    tracks = defaultdict(list)
    for f in load("rail"):
        tracks["yard" if "service" in f["properties"] else "main"].append(line_path(project(f)))
    return [f'<g class="rail {k}"><path class="bed" d="{"".join(d)}"/><path class="ties" d="{"".join(d)}"/></g>'
            for k, d in sorted(tracks.items(), reverse=True)]


def draw_trees(project):
    """Each tree is a zero-length round-capped stroke, which is far cheaper than an element."""
    chunks = defaultdict(list)
    for f in load("trees"):
        p = project(f)
        chunks[cell(p)].append(ground_to_world(p.x, p.y))
    out = []
    for css, rise in (("shade", 0), ("crown", 4), ("crown-top", 5.5)):
        for trees in chunks.values():
            d = "".join(f"M{num(x)} {num(y - rise * RISE)}h0" for x, y in sorted(trees, key=lambda t: t[1]))
            out.append(f'<path class="{css}" d="{d}"/>')
    return out


def draw_slab(region, land):
    """The front edge of the board: land shows earth, sea shows deep water."""
    out = []
    ring = orient(region).exterior
    for css, line in (("earth", ring.intersection(land.buffer(0.5))), ("deep", ring.difference(land.buffer(0.5)))):
        d = []
        for piece in parts(line, "LineString"):
            top = [ground_to_world(*c) for c in piece.coords]
            for (x0, y0), (x1, y1) in zip(top, top[1:]):
                if x1 <= x0:      # the ring runs anticlockwise, so this edge faces away
                    continue
                d.append(f"M{num(x0)} {num(y0)}L{num(x1)} {num(y1)}v{num(SLAB_DEPTH * RISE)}L{num(x0)} {num(y0 + SLAB_DEPTH * RISE)}z")
        out.append(f'<path class="{css}" d="{"".join(d)}"/>')
    return out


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


def picture(name, sprite):
    """A landmark shown as a painted picture, centred on its footprint. Returns the
    picture and the plot it stands on, which is empty if it was drawn on the footprint."""
    half_depth, half_front = sprite["depth"] / 2, sprite["frontage"] / 2
    plot = rotate(box(-half_depth, -half_front, half_depth, half_front), sprite["turn"], origin=(0, 0))
    front = rotate(Point(-half_depth, -half_front), sprite["turn"], origin=(0, 0))
    x, y = ground_to_world(front.x, front.y)
    return (f'<image href="/sprites/{name}.webp" x="{x - sprite["frontX"]:.2f}" y="{y - sprite["frontY"]:.2f}" '
            f'width="{sprite["width"]}" height="{sprite["height"]}"/>'), plot


def build_places(project, frame):
    sprites = json.loads(SPRITES.read_text())
    footprints = {f["id"]: project(f) for f in load("footprints")}
    places = []
    for lm in json.loads((ROOT / "data" / "landmarks.json").read_text()):
        shapes = [(footprints[p["osm"]].simplify(0.8), p) for p in lm["parts"]]
        anchor = unary_union([g for g, _ in shapes]).centroid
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
        lowest = -math.inf
        if "picture" in lm:
            sprite = sprites[lm["picture"]]
            image, plot = picture(lm["picture"], sprite)
            body = [image]
            whole = plot if plot.area else whole
            lowest = sprite["height"] - sprite["frontY"] if not plot.area else lowest
        elif "picture" in lm["parts"][0]:           # one picture per part, far ones first
            body = []
            for geom, part in sorted(local, key=lambda s: -(s[0].centroid.x + s[0].centroid.y)):
                x, y = ground_to_world(geom.centroid.x, geom.centroid.y)
                body.append(f'<g transform="translate({x:.2f} {y:.2f})">{picture(part["picture"], sprites[part["picture"]])[0]}</g>')
        xs, ys = zip(*(ground_to_world(*c) for c in whole.envelope.exterior.coords))
        tall = max([p["height"] for _, p in local] + [lm.get("top_height", 0)])
        size = max(max(xs) - min(xs), tall * RISE)
        x, y = ground_to_world(anchor.x, anchor.y)
        lat, lon = frame.wgs84(anchor.x, anchor.y)
        places.append({
            "slug": re.sub(r"[^a-z0-9]+", "-", lm["name"].lower().replace("'", "")).strip("-"),
            "name": lm["name"], "about": lm["about"],
            "lat": round(lat, 6), "lon": round(lon, 6),
            "east": round(anchor.x, 1), "north": round(anchor.y, 1),
            "x": round(x, 1), "y": round(y, 1),
            "grow": round(lm["min_px"] / size, 4),   # sprite scale per metre-per-pixel
            "drop": round(max(*ys, lowest)),                  # how far below the anchor the label goes
            "radius": round(max(whole.hausdorff_distance(Point(0, 0)), 8)),
            "sprite": "".join(body),
        })
    return sorted(places, key=lambda p: p["y"])      # far to near, which is drawing order


def map_style():
    """map-style.css with the "day" colours as fallbacks."""
    settings = json.loads((ROOT / "web" / "appsettings.json").read_text())
    day = settings["Map"]["Schemes"]["day"]["Colours"]
    return re.sub(r"var\(--map-([a-z-]+)\)", lambda m: f"var(--map-{m[1]}, {day[m[1]]})",
                  (ROOT / "scripts" / "map-style.css").read_text())


# --- assembly --------------------------------------------------------------------
def main():
    region_wgs84 = shape(json.loads((REGION_DIR / "playable-area.geojson").read_text())["geometry"])
    utm = [wgs84_to_utm44(lat, lon) for lon, lat in region_wgs84.exterior.coords]
    es, ns = zip(*utm)
    frame = Frame(round((min(es) + max(es)) / 2), round((min(ns) + max(ns)) / 2))

    def to_ground(geom):
        return shapely.transform(geom, lambda coords: [frame.ground(lon, lat) for lon, lat in coords])

    def project(feature):
        geom = to_ground(shape(feature["geometry"]))
        return geom if geom.is_valid else geom.buffer(0)

    region = to_ground(region_wgs84)
    land = project(load("land")[0])
    corners = [ground_to_world(*c) for c in region.exterior.coords]
    x0, x1 = min(x for x, _ in corners), max(x for x, _ in corners)
    y0, y1 = min(y for _, y in corners), max(y for _, y in corners) + SLAB_DEPTH * RISE
    places = build_places(project, frame)
    taken = {p["name"] for p in places}      # "Town Hall" is both a landmark and a suburb
    suburbs = []
    for f in load("places"):
        x, y = ground_to_world(*project(f).coords[0])
        if f["properties"]["name"] not in taken:
            suburbs.append({"name": f["properties"]["name"], "x": round(x, 1), "y": round(y, 1)})

    bounds = [round(v) for v in (x0, y0, x1 - x0, y1 - y0)]
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(map(str, bounds))}">',
        "<!-- Generated by scripts/generate-map.py. Do not edit by hand. "
        "Map data (c) OpenStreetMap contributors, ODbL. -->",
        f"<style>{map_style()}</style>",
        '<g id="geography">',
        '<g id="slab">', *draw_slab(region, land), "</g>",
        f'<g id="ground" transform="{GROUND_MATRIX}">',
        *draw_ground(project, land, load("water")),
        f'<g id="boundary"><path d="{area_path(region)}"/></g>',
        '<g id="rail">', *draw_rail(project), "</g>",
        '<g id="roads">', *draw_roads(project), "</g>",
        "</g>",
        '<g id="trees" class="trees">', *draw_trees(project), "</g>",
        "</g>",
        "</svg>",
    ]
    GEOGRAPHY.write_text("\n".join(svg) + "\n")
    WORLD.write_text(json.dumps({
        "originE": frame.origin_e, "originN": frame.origin_n, "bounds": bounds,
        "places": places, "suburbs": suburbs,
    }, indent=1, ensure_ascii=False) + "\n")
    for path in (GEOGRAPHY, WORLD):
        print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size / 1024:.0f} KiB)")


if __name__ == "__main__":
    main()

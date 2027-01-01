"""Turns maps and drawings into the `plan` part of a recipe.

    from_osm(ids or box)   buildings of data/region/clipped.osm.pbf
    from_geojson(file)     Polygon features in longitude and latitude
    from_svg(file)         a drawing to scale
    from_sketch(photo)     a photographed or scanned pen drawing

All of them return recipes that still need nothing but a look: [{name, plan, place, height...}].
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import sys
import xml.etree.ElementTree as XML
from functools import cache
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon, box, shape
from shapely.ops import unary_union
from shapely.strtree import STRtree

from geometry import cross, main_angle, ring, tidy, unit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from geo_transform import utm44_to_wgs84, wgs84_to_utm44  # noqa: E402

REGION = ROOT / "data" / "region"
WING, YARD, MOST_YARDS = 11.5, 17, 9                         # metres across a wing and across a courtyard, for blocks too deep for one roof
STREETS = {"primary", "secondary", "tertiary", "residential", "unclassified", "living_street", "pedestrian", "trunk"}


# --- the map ----------------------------------------------------------------------------------
def metres(points):
    """Longitude and latitude to metres east and north."""
    return [wgs84_to_utm44(lat, lon) for lon, lat, *_ in points]


@cache
def map_buildings():
    """Every building of the region: {id: (Polygon in metres, tags)}."""
    done = subprocess.run(["osmium", "export", str(REGION / "clipped.osm.pbf"), "-f", "geojsonseq", "-x", "print_record_separator=false", "-u", "type_id", "--geometry-types=polygon"],
                          capture_output=True, text=True, check=True).stdout
    out = {}
    for line in done.splitlines():
        if '"building"' not in line:
            continue
        thing = json.loads(line)
        if "building" not in thing["properties"]:
            continue
        number = int(thing["id"][1:])                     # osmium numbers areas: twice the way, or twice the relation plus one
        name = f"r{(number - 1) // 2}" if number % 2 else f"w{number // 2}"
        for part in thing["geometry"]["coordinates"] if thing["geometry"]["type"] == "MultiPolygon" else [thing["geometry"]["coordinates"]]:
            area = Polygon(metres(part[0]), [metres(h) for h in part[1:]])
            if area.is_valid and (name not in out or area.area > out[name][0].area):
                out[name] = (area, thing["properties"])
    return out


@cache
def neighbours():
    found = map_buildings()
    names = list(found)
    return names, STRtree([found[n][0] for n in names])


@cache
def streets():
    roads = json.loads((REGION / "features" / "roads.geojson").read_text())["features"]
    lines = [LineString(metres(r["geometry"]["coordinates"])) for r in roads if r["geometry"]["type"] == "LineString"]
    return lines, [r["properties"].get("highway") in STREETS for r in roads if r["geometry"]["type"] == "LineString"], STRtree(lines)


def front_wall(points):
    """The wall that faces the nearest street: near it, along it, and long."""
    lines, proper, tree = streets()
    best = (math.inf, 0)
    for k in tree.query(Polygon(points).buffer(60)):
        for i, (a, b) in enumerate(zip(points, points[1:] + points[:1])):
            long = math.dist(a, b)
            if long < 2.5:
                continue
            middle = LineString([a, b]).interpolate(.5, normalized=True)
            spot = lines[k].project(middle)
            p, q = lines[k].interpolate(max(0, spot - 2)), lines[k].interpolate(spot + 2)
            d, near = unit(a, b), lines[k].interpolate(spot)
            if p.distance(q) < .1 or cross(d, (near.x - middle.x, near.y - middle.y)) > 0:       # the street is behind this wall
                continue
            along = abs(cross(d, unit((p.x, p.y), (q.x, q.y))))
            cost = middle.distance(near) + 25 * along + (0 if proper[k] else 12) - min(long, 20) * .3
            best = min(best, (cost, i))
    return best[1]


def touching(points, others):
    """Numbers of the walls that stand against another building."""
    out = []
    for i, (a, b) in enumerate(zip(points, points[1:] + points[:1])):
        long = math.dist(a, b)
        if long < 1:
            continue
        d = unit(a, b)
        n = (d[1], -d[0])
        strip = Polygon([a, b, (b[0] + n[0] * .8, b[1] + n[1] * .8), (a[0] + n[0] * .8, a[1] + n[1] * .8)])
        if any(strip.intersection(o).area > .45 * strip.area for o in others):
            out.append(i)
    return out


def number(text):
    found = re.match(r"\s*(\d+(?:\.\d+)?)", str(text or ""))
    return float(found.group(1)) if found else None


def plan_of(area, source, near=(), front=None):
    """(plan, place) of a polygon in metres east and north."""
    points = tidy(list(area.exterior.coords))
    front = front_wall(points) if front is None else front
    shared = [i for i in touching(points, near) if i != front]
    a, b = points[front], points[(front + 1) % len(points)]
    d = unit(a, b)
    bearing = math.degrees(math.atan2(d[1], -d[0])) % 360                  # compass direction of the outward side
    # The model's origin is the middle of the plot as seen from the front.
    spin = lambda p, s: (p[0] * d[0] + s * p[1] * d[1], -s * p[0] * d[1] + p[1] * d[0])
    turned = [spin(p, 1) for p in points]
    middle = spin(tuple((min(c) + max(c)) / 2 for c in zip(*turned)), -1)
    lat, lon = utm44_to_wgs84(*middle)
    move = lambda p: [round(p[0] - middle[0], 2), round(p[1] - middle[1], 2)]
    plan = {"outline": [move(p) for p in points], "front": front, "source": source}
    if shared:
        plan["shared"] = shared
    inside = Polygon(points).buffer(-4.5)
    courts = [tidy(list(h.coords)) for h in area.interiors if Polygon(h).area > max(12, .85 * Polygon(h).minimum_rotated_rectangle.area) and inside.contains(Polygon(tidy(list(h.coords))))]
    courts = courts or yards(Polygon(points))
    if courts:
        plan["courts"] = [[move(p) for p in c] for c in courts[:MOST_YARDS]]
    return plan, {"lat": round(lat, 7), "lon": round(lon, 7), "bearing": round(bearing, 1) % 360}


def largest_box(shape, x0, y0, x1, y1, narrowest=5):
    """A level rectangle inside both `shape` and these bounds: a small square that grows on all sides."""
    place = shape.intersection(box(x0, y0, x1, y1))
    if place.area < narrowest ** 2:
        return None
    middle = shapely.maximum_inscribed_circle(place)
    if middle.length < narrowest * .499:                  # its radius: half the side of the smallest box that will do
        return None
    (x, y), half = middle.coords[0], middle.length * .7
    now = [x - half, y - half, x + half, y + half]
    for step in (4, 1, .25):
        grew = True
        while grew:
            grew = False
            for i, limit in enumerate((x0, y0, x1, y1)):
                more = now.copy()
                more[i] = max(limit, now[i] - step) if i < 2 else min(limit, now[i] + step)
                if more[i] != now[i] and shape.contains(box(*more)):
                    now, grew = more, True
    return box(*now) if min(now[2] - now[0], now[3] - now[1]) >= narrowest else None


def yards(shape):
    """Courtyards for a block too deep for one roof: wings along the walls, and across it where it is long."""
    if shapely.maximum_inscribed_circle(shape).length < WING * 1.2:
        return []
    angle = main_angle(ring(list(shape.exterior.coords)))
    level = shapely.affinity.rotate(shape.buffer(-WING, join_style="mitre").simplify(1), -angle, origin=(0, 0), use_radians=True)
    x0, y0, x1, y1 = level.bounds
    columns, rows = (max(1, round((long + WING) / (YARD + WING))) for long in (x1 - x0, y1 - y0))
    while columns * rows > MOST_YARDS:
        columns, rows = (columns - 1, rows) if columns >= rows else (columns, rows - 1)
    wide, deep = (x1 - x0 + WING) / columns, (y1 - y0 + WING) / rows
    out = []
    for c in range(columns):
        for r in range(rows):
            x, y = x0 + c * wide, y0 + r * deep
            court = largest_box(level, x, y, x + wide - WING, y + deep - WING, 7)
            if court and court.area > 45:
                out.append(shapely.affinity.rotate(court, angle, origin=(0, 0), use_radians=True))
    return [tidy(list(p.exterior.coords)) for p in sorted(out, key=lambda p: -p.area)]


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")


def guess_type(area, tags):
    """A first guess, to be corrected by hand."""
    if any(tags.get(k) for k in ("office", "government", "tourism", "historic")) or tags.get("amenity") in ("townhall", "library", "courthouse", "bank", "post_office", "theatre") \
            or tags.get("building") in ("civic", "public", "government", "hotel", "office") or area > 600:
        return "civic"
    if tags.get("shop") or tags.get("building") in ("retail", "commercial", "shop"):
        return "shophouse"
    return "bungalow" if tags.get("building") in ("house", "detached", "bungalow") and area > 110 else "shophouse"


def recipe_of(name, area, tags, source, near):
    plan, place = plan_of(area, source, near)
    seed = int(re.sub(r"\D", "", name) or 1) % 100000                          # neighbours should not look alike
    out = {"schemaVersion": 1, "name": slug(tags.get("name")) or slug(name), "type": guess_type(area.area, tags), "seed": seed, "plan": plan, "place": place}
    floors, tall = number(tags.get("building:levels")), number(tags.get("height"))
    if floors:
        out["height"] = {"floors": int(max(1, min(5, floors)))}
    if tall and tall > 4:
        out.setdefault("height", {})["walls"] = round(min(30, tall * .8), 1)       # OSM's height includes the roof
    return out


def from_osm(ids=(), within=None):
    """`ids`: OpenStreetMap ways and relations such as w1164774105. `within`: south, west, north, east in degrees."""
    found = map_buildings()
    names, tree = neighbours()
    if within:
        s, w, n, e = within
        frame = box(*metres([(w, s)])[0], *metres([(e, n)])[0])
        ids = [names[i] for i in tree.query(frame) if frame.contains(found[names[i]][0].centroid) and 20 < found[names[i]][0].area < 12000]
    out = []
    for name in ids:
        if name not in found:
            raise SystemExit(f"{name}: no such building in {REGION.name}/clipped.osm.pbf (ids look like w1164774105 or r3524649)")
        area, tags = found[name]
        near = [found[names[i]][0] for i in tree.query(area.buffer(1)) if names[i] != name]
        out.append(recipe_of(name, area, tags, f"osm:{name}", near))
    return out


def from_geojson(file):
    """Polygons in longitude and latitude. Properties understood: name, front (wall number), building:levels, height."""
    data = json.loads(Path(file).read_text())
    things = data["features"] if data["type"] == "FeatureCollection" else [data if data["type"] == "Feature" else {"geometry": data, "properties": {}}]
    areas = []
    for t in things:
        g = shape(t["geometry"])
        for part in getattr(g, "geoms", [g]):
            if part.geom_type == "Polygon":
                areas.append((Polygon(metres(part.exterior.coords), [metres(h.coords) for h in part.interiors]), t.get("properties") or {}))
    out = []
    for i, (area, tags) in enumerate(areas):
        near = [a for k, (a, _) in enumerate(areas) if k != i]
        one = recipe_of(f"{Path(file).stem}-{i + 1}" if len(areas) > 1 else Path(file).stem, area, tags, f"geojson:{Path(file).name}", near)
        if isinstance(tags.get("front"), int):
            # The number refers to the drawn corners; find that wall again after tidying.
            a, b = metres(list(t_coords(things, i)))[tags["front"]:tags["front"] + 2]
            corners = tidy(list(area.exterior.coords))
            spot = LineString([a, b]).interpolate(.5, normalized=True)
            front = min(range(len(corners)), key=lambda k: LineString([corners[k], corners[(k + 1) % len(corners)]]).distance(spot))
            one["plan"], one["place"] = plan_of(area, one["plan"]["source"], near, front)
        out.append(one)
    return out


def t_coords(things, i):
    rings = []
    for t in things:
        g = shape(t["geometry"])
        rings += [p.exterior.coords for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon"]
    return rings[i]


# --- drawings --------------------------------------------------------------------------------------
def path_points(d):
    """Corners of an SVG path made of straight lines."""
    out, at, words = [], (0.0, 0.0), re.findall(r"[A-Za-z]|-?\d*\.?\d+(?:e-?\d+)?", d)
    i, step = 0, None
    while i < len(words):
        if words[i].isalpha():
            step = words[i]
            i += 1
            if step in "zZ":
                continue
            if step.upper() not in "MLHV":
                raise SystemExit(f"SVG path uses '{step}': only straight lines (M L H V Z) are understood")
        near = at if step.islower() else (0, 0)
        if step in "hH":
            at, i = (near[0] + float(words[i]), at[1]), i + 1
        elif step in "vV":
            at, i = (at[0], near[1] + float(words[i])), i + 1
        else:
            at, i = (near[0] + float(words[i]), near[1] + float(words[i + 1])), i + 2
            step = {"m": "l", "M": "L"}.get(step, step)
        out.append(at)
    return out


def svg_shapes(file):
    """[(corners, closed, class and id words)]"""
    out = []
    for e in XML.parse(file).iter():
        kind, get = e.tag.split("}")[-1], lambda k: float(e.get(k, 0))
        if e.get("transform"):
            raise SystemExit("SVG: shapes with a transform are not understood; ungroup or flatten the drawing first")
        words = set((e.get("class", "") + " " + e.get("id", "")).split())
        if kind == "rect":
            x, y, w, h = map(get, ("x", "y", "width", "height"))
            out.append(([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True, words))
        elif kind == "line":
            out.append(([(get("x1"), get("y1")), (get("x2"), get("y2"))], False, words))
        elif kind in ("polygon", "polyline"):
            n = [float(v) for v in re.findall(r"-?\d*\.?\d+", e.get("points", ""))]
            out.append((list(zip(n[::2], n[1::2])), kind == "polygon", words))
        elif kind == "path":
            out.append((path_points(e.get("d", "")), "z" in e.get("d", "").lower(), words))
    return out


def drawn(area, name, source, marks=()):
    """A recipe from a polygon in metres with the street at the bottom. marks: [(corners, word)] on its walls."""
    points = tidy(list(area.exterior.coords))
    walls = [LineString([a, b]) for a, b in zip(points, points[1:] + points[:1])]
    find = lambda line: min(range(len(walls)), key=lambda i: walls[i].distance(LineString(line).interpolate(.5, normalized=True)))
    fronts = [find(line) for line, word in marks if word == "front"]
    if not fronts:                                        # the lowest wall that runs across, long ones first
        flat = [(w.centroid.y - .2 * w.length, i) for i, w in enumerate(walls) if unit(*w.coords)[0] > .7]
        fronts = [min(flat)[1]] if flat else [0]
    x0, y0, x1, y1 = Polygon(points).bounds
    move = lambda p: [round(p[0] - (x0 + x1) / 2, 2), round(p[1] - (y0 + y1) / 2, 2)]
    fronts = list(dict.fromkeys(fronts))
    plan = {"outline": [move(p) for p in points], "front": fronts[0] if len(fronts) == 1 else fronts, "source": source}
    shared = sorted({find(line) for line, word in marks if word == "shared"} - set(fronts))
    if shared:
        plan["shared"] = shared
    courts = [tidy(list(h.coords)) for h in area.interiors if Polygon(h).area > 6]
    if courts:
        plan["courts"] = [[move(p) for p in c] for c in courts[:4]]
    return [{"schemaVersion": 1, "name": slug(name), "type": "shophouse" if Polygon(points).area < 300 else "civic", "plan": plan}]


def from_svg(file, scale=None, width=None):
    """The largest closed shape is the outline, closed shapes inside it are courtyards, and lines of class
    `front` or `shared` mark walls. `scale`: metres to a drawing unit; or `width`: metres across the outline."""
    shapes = svg_shapes(file)
    closed = [(Polygon(p), w) for p, c, w in shapes if c and len(p) > 2]
    if not closed:
        raise SystemExit(f"{file}: no closed shape found")
    outline = max((p for p, _ in closed), key=lambda p: p.area)
    holes = [p for p, _ in closed if p is not outline and outline.contains(p)]
    x0, _, x1, _ = outline.bounds
    scale = width / (x1 - x0) if width else scale or 1
    real = lambda points: [(x * scale, -y * scale) for x, y in points]        # SVG's y points down
    marks = [(real(p), word) for p, c, words in shapes if not c for word in ("front", "shared") if word in words]
    return drawn(Polygon(real(outline.exterior.coords), [real(h.exterior.coords) for h in holes]), Path(file).stem, f"svg:{Path(file).name}", marks)


def from_sketch(file, width):
    """Dark lines on light paper, seen straight from above, with the street at the bottom. `width`: metres across."""
    from PIL import Image, ImageFilter, ImageOps
    from scipy import ndimage

    picture = ImageOps.exif_transpose(Image.open(file)).convert("L")
    picture.thumbnail((1000, 1000))
    light = np.asarray(picture, float)
    paper = np.asarray(picture.filter(ImageFilter.GaussianBlur(40)), float)            # evens out shadows on the paper
    ink = ndimage.binary_dilation(light < paper - 28, iterations=2)
    # Rooms are what the pen encloses: every patch of paper that does not reach the edge of the photo.
    patches, count = ndimage.label(~ink)
    edge = set(np.unique(np.concatenate([patches[0], patches[-1], patches[:, 0], patches[:, -1]])))
    inside = [k for k in range(1, count + 1) if k not in edge]
    sizes = ndimage.sum_labels(np.ones_like(patches), patches, inside) if inside else []
    if not len(sizes) or max(sizes) < .02 * light.size:
        raise SystemExit(f"{file}: no closed outline found; close the gaps in the pen line, or photograph it with more contrast")
    whole = ndimage.binary_fill_holes(np.isin(patches, [k for k, s in zip(inside, sizes) if s > .002 * light.size]) | ink)
    whole = ndimage.binary_opening(whole, iterations=5)                                 # drops loose strokes and lettering
    parts, count = ndimage.label(whole)
    biggest = 1 + int(np.argmax(ndimage.sum_labels(whole, parts, range(1, count + 1))))
    runs = []
    for y, row in enumerate(parts == biggest):
        steps = np.flatnonzero(np.diff(np.concatenate([[0], row.view(np.int8), [0]])))
        runs += [box(a, -y - 1, b, -y) for a, b in zip(steps[::2], steps[1::2])]
    area = unary_union(runs).buffer(0)
    area = max(getattr(area, "geoms", [area]), key=lambda g: g.area)
    x0, _, x1, _ = area.bounds
    scale = width / (x1 - x0)
    points = [(x * scale, y * scale) for x, y in Polygon(area.exterior).simplify(max(2.5, .3 / scale)).exterior.coords]
    return drawn(Polygon(points), Path(file).stem, f"sketch:{Path(file).name}")

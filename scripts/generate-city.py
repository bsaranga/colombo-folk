#!/usr/bin/env python3
"""Build the 3D city: its first buildings on their parcels, the landmarks, and the ground.

in:   web/Data/land.json (see generate-land.py), data/hotspots.json, data/blocks.json, data/districts.json,
      data/region/ (see extract-features.py), data/landmarks.json,
      3d-experiments/generator, 3d-experiments/landmarks and the pictures in 3d-experiments/viewer/library
out:  web/wwwroot/city/tiles/<column>-<row>.glb     buildings with their windows, in squares of TILE metres
      web/wwwroot/city/masses/<column>-<row>.glb    the same as bare walls and roofs, in squares of BLOCK metres
      web/wwwroot/city/ground/<column>-<row>.glb    streets, water, greens and trees, in squares of BLOCK metres
      web/wwwroot/city/ground.glb                   the whole ground with little detail
      web/wwwroot/city/landmarks/<name>-<level>.glb   the landmarks, "near" and "far"
      web/wwwroot/city/library/                     the pictures these need
      web/Data/city.json                            what there is, for the server

    python3 scripts/generate-city.py                                  the whole city
    python3 scripts/generate-city.py --within 6.90,79.85,6.92,79.87   buildings of a part: south,west,north,east

seeds.py decides what stands where. Landmarks are modelled by hand, see 3d-experiments/landmarks.
"""
from __future__ import annotations

import argparse
import importlib
import json
import math
import shutil
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import Polygon, box
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parent.parent
GENERATOR = ROOT / "3d-experiments" / "generator"
LIBRARY = ROOT / "3d-experiments" / "viewer" / "library"
OUT, INDEX = ROOT / "web" / "wwwroot" / "city", ROOT / "web" / "Data" / "city.json"
LAND, DISTRICTS = ROOT / "web" / "Data" / "land.json", ROOT / "data" / "districts.json"
sys.path[:0] = [str(GENERATOR), str(GENERATOR.parent / "landmarks"), str(ROOT / "scripts")]

from geo_transform import wgs84_to_utm44  # noqa: E402
import make as landmark  # noqa: E402
from mesh import Mesh  # noqa: E402
import seeds  # noqa: E402

TILE, BLOCK = 250, 1000
MAIN = ("trunk", "primary", "secondary")
ROOM = 4                   # metres that stay free around a landmark
SHADE = .8                 # of bare walls: what windows and eaves take off their brightness
DETAIL = {"tolerance": .3, "smallest": 4, "detail": 2,
          "roads": {"trunk", "primary", "secondary", "tertiary", "local", "construction", "service", "foot"}}


def modern(road):
    """Motorways, and the elevated roads still being built: on the map in the air, here they would lie on the houses."""
    return road["highway"].startswith("motorway") or road["highway"] == "construction" and road.get("bridge", "no") != "no"


# --- buildings --------------------------------------------------------------------------------
@cache
def average(material):
    """The colour of a material from far away, in linear light."""
    from PIL import Image
    light = np.asarray(Image.open(LIBRARY / f"{material}_base.webp").convert("RGB").resize((64, 64), Image.Resampling.BOX), float) / 255
    return np.where(light <= .04045, light / 12.92, ((light + .055) / 1.055) ** 2.4).mean((0, 1))


def make_tile(job):
    """One square of the city. Runs in its own process. Points are metres from the square's middle.
    Returns its name, triangles by material, size, what went wrong, and its buildings as masses."""
    from building import Building
    from recipe import BadRecipe, fill
    name, (east, north), recipes = job
    tile, masses, problems = Mesh(), [], []
    for recipe, (e, n) in recipes:
        try:
            full = fill(recipe)
        except BadRecipe as problem:
            problems.append(f"{recipe['name']}: {problem}")
            continue
        turn = math.radians(180 - recipe["place"]["bearing"])            # unturned, the entrance faces south
        c, s = math.cos(turn), math.sin(turn)
        spin, put = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]), (e - east, n - north, 0)
        for material, pieces in Building(full, "far").mesh.pieces.items():
            for at, normal, uv, colour, index in pieces:
                tile.add(material, at @ spin + put, normal @ spin, uv, colour, index)
        for material, pieces in Building(full, "mass").mesh.pieces.items():
            tint = average(material) * (1 if material.startswith("roof") else SHADE)
            for at, normal, uv, colour, index in pieces:
                masses.append((at @ spin + put, normal @ spin, uv, np.clip(colour[:, :3] * tint, 0, 1), index))
    data = tile.glb(name, {})
    (OUT / "tiles" / f"{name}.glb").write_bytes(data)
    return name, {m: sum(len(p[4]) for p in pieces) for m, pieces in tile.pieces.items()}, len(data), problems, masses


def make_masses(job):
    """The bare buildings of one large square, each tile apart, so that the browser can hide it. Points are metres from the square's middle."""
    name, tiles = job
    mesh = Mesh()
    for tile, (east, north), pieces in tiles:
        for at, normal, uv, colour, index in pieces:
            mesh.add(tile, at + (east, north, 0), normal, uv, colour, index)
    data = mesh.glb(name, {}, pictures=False)
    (OUT / "masses" / f"{name}.glb").write_bytes(data)
    return mesh.triangle_count(), len(data)


def make_landmark(job):
    """One landmark at one level. Returns what make_tile does, and its height."""
    slug, level, plot = job
    mesh = landmark.build(slug, level, plot)
    data = mesh.glb(slug, {})
    (OUT / "landmarks" / f"{slug}-{level}.glb").write_bytes(data)
    return f"{slug}-{level}", {m: sum(len(p[4]) for p in pieces) for m, pieces in mesh.pieces.items()}, len(data), float(mesh.bounds()[1][2])


def footprint(mesh, faces, middle):
    """The ground a model stands on, on the map."""
    corners = np.concatenate([at[index] for pieces in mesh.pieces.values() for at, _, _, _, index in pieces])
    low = corners[(corners[:, :, 2].min(1) < 3) & (corners[:, :, 2].max(1) > .5)][:, :, :2]
    shape = shapely.union_all(shapely.buffer(shapely.polygons(low), .1, quad_segs=1))
    shape = shapely.union_all([Polygon(p.exterior) for p in shapely.get_parts(shape)])
    return shapely.affinity.translate(shapely.affinity.rotate(shape, 180 - faces, origin=(0, 0)), *middle)


def without_drives(surface, yards):
    """Takes the driveways and footpaths off the land that is built on: they lead to what stands there today."""
    for groups in surface.roads.values():
        for (_, group, *_), lines in groups.items():
            if group in ("service", "foot"):
                cut = shapely.difference(np.array(lines, dtype=object), yards)
                lines[:] = [g for g in shapely.get_parts(cut) if g.length > 9]                # not the stubs at the kerb
    return surface


def plan_landmarks(maps, project, ground):
    """[(name, middle, plot as the model wants it, its address in the game, the ground it takes)], and the map's shapes"""
    shapes, owner, out = {}, {}, []
    for lm, parts, _ in maps.landmarks(project):
        for shape, part in parts:
            shapes[part["osm"]], owner[part["osm"]] = shape, "/places/" + maps.slug(lm["name"])
    for b in json.loads((ROOT / "web" / "Data" / "buildings.json").read_text()):
        if "plot" in b:
            e, n = ground(b["lat"], b["lon"])
            shapes[b["slug"]], owner[b["slug"]] = Polygon([(x + e, y + n) for x, y in b["plot"]]), "/buildings/" + b["slug"]
    for slug, about in landmark.LANDMARKS.items():
        key = about.get("osm") or about["building"]
        middle, plot = landmark.plot_of(shapes[key], about["faces"])
        out.append((slug, middle, plot, owner[key], footprint(landmark.build(slug, "far", plot), about["faces"], middle)))
    return out, shapes


def read_land():
    """The plots that may be built on: all but those that the studio keeps open."""
    if not LAND.exists():
        raise SystemExit("The land has not been measured yet. Run python3 scripts/generate-land.py first.")
    chosen = json.loads(DISTRICTS.read_text())["plots"] if DISTRICTS.exists() else {}
    return [p for p in json.loads(LAND.read_text())["plots"] if p["id"] not in chosen or chosen[p["id"]]]


def seed(job):
    plots, town = job
    return [s for plot in plots for s in seeds.seed_plot(plot, town)]


def plan_city(maps, within=None, pool=None):
    """Everything that stands in the city, before any of it is made."""
    import layouts
    frame, region, project = maps.survey()
    ground = lambda lat, lon: tuple(a - b for a, b in zip(wgs84_to_utm44(lat, lon), (frame.origin_e, frame.origin_n)))
    to_utm = lambda shape: shapely.affinity.translate(shape, frame.origin_e, frame.origin_n)
    here = lambda shape: shapely.affinity.translate(shape, -frame.origin_e, -frame.origin_n)
    marks, shapes = plan_landmarks(maps, project, ground)
    plots = read_land()
    yards = shapely.union_all([Polygon(p["outline"][0], p["outline"][1:]) for p in plots] + [m[4] for m in marks])
    surface = without_drives(maps.Ground(project, region, modern), yards)
    drawing = surface.at(DETAIL)

    # What was there first: landmarks, buildings with a recipe of their own, and the roofs at the stations.
    fixed, taken = [], [m[4] for m in marks]
    modelled = {about.get("building") for about in landmark.LANDMARKS.values()}
    by_hand = {r["plan"]["source"]: r for r in (json.loads(p.read_text()) for p in sorted((GENERATOR / "recipes").glob("*.json"))) if r["type"] == "civic"}
    found = {name: (here(shape).simplify(.3), tags) for name, (shape, tags) in layouts.map_buildings().items()}
    for source, recipe in by_hand.items():
        if source.removeprefix("osm:") in found:
            fixed.append(recipe)
            taken.append(found[source.removeprefix("osm:")][0])
    for b in json.loads((ROOT / "web" / "Data" / "buildings.json").read_text()):       # those without a model of their own
        if "plot" in b and b["slug"] not in modelled:
            own = seeds.Seed(b["slug"], shapes[b["slug"]], (0, -1), {"type": "grand", "height": {"floors": max(1, min(6, round(b.get("height", 14) / 4.5)))}})
            fixed.append(seeds.recipe_of(own, [], to_utm))
            taken.append(own.shape)
    tracks = [line for lines in surface.rail.values() for line in lines]
    bands = [band for groups in drawing.roads.values() for (_, group, width, _), lines in groups if group not in ("foot", "construction")
             for band in shapely.buffer(lines.tree.geometries, width / 2, cap_style="flat")]
    roofs = seeds.platform_roofs(found, shapely.STRtree(shapely.buffer(tracks, 1.3)), shapely.STRtree(bands))

    main = [line for groups in surface.roads.values() for (_, group, *_), lines in groups.items() if group in MAIN for line in lines]
    town = seeds.Town(seeds.read_hotspots(ground), shapely.get_parts(surface.sea.boundary.segmentize(200)), tracks, main)
    jobs = [(plots[i:i + 24], town) for i in range(0, len(plots), 24)]
    grown = [s for some in (pool.map if pool else map)(seed, jobs) for s in some]
    taken = shapely.buffer(taken, ROOM)
    out, standing = [], shapely.STRtree(taken)
    for s in roofs + grown:
        if within and not box(*ground(*within[:2]), *ground(*within[2:])).contains(s.shape.centroid):
            continue
        if any(s.shape.intersection(taken[i]).area > 1 for i in standing.query(s.shape, "intersects")):
            continue
        out.append(s)
    out = seeds.apart(out)
    near, recipes = shapely.STRtree([s.shape for s in out]), list(fixed)
    for i, s in enumerate(out):
        beside = [out[k] for k in near.query(s.shape, "dwithin", 1) if k != i and s.kind != "platform"]
        recipes.append(seeds.recipe_of(s, [o.shape for o in beside if o.floors >= s.floors - 1], to_utm))        # above a much lower neighbour, a wall has windows
    spots = [ground(r["place"]["lat"], r["place"]["lon"]) for r in recipes]
    walls = [Polygon(np.array(r["plan"]["outline"]) + spot) for r, spot in zip(recipes, spots)]
    return City(region, list(zip(recipes, spots)), walls, marks, yards, drawing, surface)


@dataclass
class City:
    region: object
    recipes: list              # [(recipe for the generator, where its middle is)]
    walls: list                # the ground each of them takes
    marks: list                # the landmarks, see plan_landmarks
    yards: object              # land that is built on
    drawing: object            # streets, water and greens with all their detail
    surface: object            # the Ground it was drawn from


# --- the ground -------------------------------------------------------------------------------
def layers(drawing):
    """What a drawing of generate-map.py paints, in order: (name of the colour, shape)."""
    def band(lines, width):
        return shapely.union_all(shapely.buffer(lines.tree.geometries, width / 2, quad_segs=3))
    yield from drawing.areas
    for css, width, lines in drawing.streams:
        yield "inland" if css == "stream" else css, band(lines, width)
    yield from drawing.over
    for _, lines in drawing.rail:
        yield "rail", band(lines, 2.6)
    if drawing.plazas is not None:
        yield "plaza", drawing.plazas
    for bridge, groups in drawing.roads.items():
        for css in ("curb", "road"):
            for (_, group, width, _), lines in groups:
                if css == "road":
                    yield f"road-{group}", band(lines, width)
                elif group not in ("foot", "construction"):
                    yield "bridge-curb" if bridge else "curb", band(lines, width + 2.4)


def flat(mesh, name, shape):
    """Fill a shape on the ground with triangles that face up."""
    polygons = [p for p in shapely.get_parts(shapely.get_parts(shape)) if p.geom_type == "Polygon" and p.area > .05]
    if not polygons:
        return
    corners = shapely.get_coordinates(shapely.get_parts(shapely.constrained_delaunay_triangles(polygons))).reshape(-1, 4, 2)[:, :3]
    across, along = corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    down = across[:, 0] * along[:, 1] - across[:, 1] * along[:, 0] < 0
    corners[down] = corners[down][:, ::-1]
    points, index = np.unique(corners.reshape(-1, 2).round(2), axis=0, return_inverse=True)
    mesh.add(name, np.column_stack([points, np.zeros(len(points))]), np.tile((0, 0, 1), (len(points), 1)), np.zeros((len(points), 2)), np.ones(3), index)


def trees(mesh, spots):
    """Round crowns on short trunks. No two the same size."""
    rings, sides = [(.35, 2.2), (1, 3.6), (.95, 5.2), (.5, 6.6)], 6
    at, normal, index = [], [], []
    for r, z in rings:
        for i in range(sides):
            a = 2 * math.pi * (i + .5 * (z > 3)) / sides
            at.append((3.4 * r * math.cos(a), 3.4 * r * math.sin(a), z))
            normal.append((math.cos(a) * r, math.sin(a) * r, (z - 4.3) / 2.6))
    at.append((0, 0, 7.1)), normal.append((0, 0, 1))
    for k in range(len(rings)):
        for i in range(sides):
            a, b = k * sides + i, k * sides + (i + 1) % sides
            index += [(a, b, len(at) - 1)] if k == len(rings) - 1 else [(a, b, b + sides), (a, b + sides, a + sides)]
    at, normal = np.array(at), np.array(normal) / np.linalg.norm(normal, axis=1)[:, None]
    trunk = [(.25 * math.cos(a), .25 * math.sin(a), z) for z in (0, 2.6) for a in (0, 2.1, 4.2)]
    for p in spots:
        size = .75 + (p.x * 7.3 + p.y * 3.1) % .6
        mesh.add("tree", at * size + (p.x, p.y, 0), normal, np.zeros((len(at), 2)), np.ones(3), index)
        mesh.add("trunk", np.array(trunk) * size + (p.x, p.y, 0), [(x * 4, y * 4, 0) for x, y, _ in trunk], np.zeros((6, 2)), np.ones(3), [(i, (i + 1) % 3, (i + 1) % 3 + 3) for i in range(3)] + [(i, (i + 1) % 3 + 3, i + 3) for i in range(3)])


GROUND = None                                             # in each process: (the drawing with all its detail, trees)


def learn_ground(walls):
    """Reads the map once in every process that draws the ground."""
    global GROUND
    maps = importlib.import_module("generate-map")
    _, region, project = maps.survey()
    surface, built = maps.Ground(project, region, modern), shapely.STRtree(walls)
    plots = [Polygon(p["outline"][0], p["outline"][1:]) for p in read_land()]
    whole = surface.at(maps.LEVELS[0])
    surface = without_drives(surface, shapely.union_all(plots + walls))
    GROUND = surface.at(DETAIL), [p for p in surface.trees if not len(built.query(p, "dwithin", 3))], whole


def make_ground(job):
    """One large square of the ground, or all of it without the detail. Points are metres from the square's middle."""
    name, square = job
    drawing, standing, whole = GROUND
    mesh, window = Mesh(), square and box(*square)
    middle = ((square[0] + square[2]) / 2, (square[1] + square[3]) / 2) if square else (0, 0)
    for count, (colour, shape) in enumerate(layers(drawing if square else whole), 1):     # the browser paints them in this order
        part = shape.intersection(window) if square else shape
        flat(mesh, f"{count:03}-{colour}", shapely.affinity.translate(part, -middle[0], -middle[1]))
    if square:
        trees(mesh, [shapely.affinity.translate(p, -middle[0], -middle[1]) for p in standing if window.contains(p)])
    if not mesh.pieces:
        return name, 0, 0
    data = mesh.glb(name, {}, pictures=False)
    (OUT / (f"ground/{name}.glb" if square else "ground.glb")).write_bytes(data)
    return name, mesh.triangle_count(), len(data)


# --- everything ---------------------------------------------------------------------------------
def copy_pictures(used):
    """The pictures of these materials. Returns what the browser needs to know about each."""
    rules = json.loads((LIBRARY / "materials.json").read_text())
    about = {name: {"pictures": rules["cutouts"].get(name, name), "kind": "cutout" if name in rules["cutouts"] else "stain" if name in rules["stains"] else "plain"} for name in sorted(used)}
    (OUT / "library").mkdir()
    for pictures in {a["pictures"] for a in about.values()}:
        for file in ("base.webp", "orm.webp", "normal.avif"):
            shutil.copy(LIBRARY / f"{pictures}_{file}", OUT / "library")
    shutil.copy(LIBRARY / "sky.hdr", OUT / "library")
    return about


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--within", type=lambda text: tuple(map(float, text.split(","))), help="south,west,north,east in degrees")
    within = parser.parse_args().within
    started, maps = time.time(), importlib.import_module("generate-map")
    with ProcessPoolExecutor(6) as pool:
        city = plan_city(maps, within, pool)
        region, marks = city.region, city.marks
        west, south = (math.floor(v / BLOCK) * BLOCK for v in region.bounds[:2])
        middle = lambda c, r, size: (west + (c + .5) * size, south + (r + .5) * size)
        tiles = defaultdict(list)
        for recipe, (e, n) in city.recipes:
            tiles[int((e - west) // TILE), int((n - south) // TILE)].append((recipe, (e, n)))

        if OUT.exists():
            shutil.rmtree(OUT)                            # everything in it is made here
        for folder in ("tiles", "masses", "ground", "landmarks"):
            (OUT / folder).mkdir(parents=True)
        models = pool.map(make_landmark, [(slug, level, plot) for slug, _, plot, _, _ in marks for level in landmark.LEVELS])
        done = list(pool.map(make_tile, [(f"{c}-{r}", middle(c, r, TILE), what) for (c, r), what in sorted(tiles.items())]))
        blocks = defaultdict(list)
        for (c, r), (name, *_, pieces) in zip(sorted(tiles), done):
            block = c * TILE // BLOCK, r * TILE // BLOCK
            blocks[block].append((name, np.subtract(middle(c, r, TILE), middle(*block, BLOCK)), pieces))
        masses = list(pool.map(make_masses, [(f"{c}-{r}", what) for (c, r), what in sorted(blocks.items())]))
        models = list(models)
    squares = [(c, r) for c in range(math.ceil((region.bounds[2] - west) / BLOCK)) for r in range(math.ceil((region.bounds[3] - south) / BLOCK))
               if region.intersects(box(west + c * BLOCK, south + r * BLOCK, west + (c + 1) * BLOCK, south + (r + 1) * BLOCK))]
    with ProcessPoolExecutor(6, initializer=learn_ground, initargs=(city.walls + [m[4] for m in marks],)) as pool:
        ground = list(pool.map(make_ground, [("ground", None)] + [(f"{c}-{r}", (west + c * BLOCK, south + r * BLOCK, west + (c + 1) * BLOCK, south + (r + 1) * BLOCK)) for c, r in squares]))

    edge = [(round(e), round(n)) for e, n in orient(region.convex_hull.buffer(-200).simplify(20)).exterior.coords]
    used = Counter()
    for _, materials, _, problems, _ in done:
        used.update(materials)
        for problem in problems:
            print("left out", problem)
    for _, materials, _, _ in models:
        used.update(materials)
    tall = {name: round(top, 1) for name, _, _, top in models}
    INDEX.write_text(json.dumps({"tile": TILE, "block": BLOCK, "west": west, "south": south, "edge": edge, "buildings": len(city.recipes) + len(marks), "tiles": [name for name, *_ in done],
                                 "masses": [f"{c}-{r}" for c, r in sorted(blocks)], "ground": [name for name, count, _ in ground[1:] if count],
                                 "landmarks": [{"name": slug, "href": href, "east": round(e, 1), "north": round(n, 1), "faces": landmark.LANDMARKS[slug]["faces"], "top": tall[slug + "-near"],
                                                "radius": round(max(math.hypot(*p) for p in plot), 1)} for slug, (e, n), plot, href, _ in marks],
                                 "materials": copy_pictures(used)}, indent=1) + "\n")
    weight = lambda counts, sizes: f"{sum(counts):,} triangles, {sum(sizes) / 1e6:.1f} MB"
    models = [(sum(m[1].values()), m[2]) for m in models]
    print(f"{len(city.recipes)} buildings: {', '.join(f'{n} {kind}' for kind, n in Counter(r['type'] for r, _ in city.recipes).most_common())}")
    print(f"near, {len(done)} squares: {weight([sum(d[1].values()) for d in done], [d[2] for d in done])}; far, {len(masses)} squares: {weight(*zip(*masses))}")
    print(f"{len(marks)} landmarks: near {weight(*zip(*models[::2]))}; far {weight(*zip(*models[1::2]))}")
    print(f"ground: {weight([ground[0][1]], [ground[0][2]])}; {len(squares)} squares: {weight(*list(zip(*ground[1:]))[1:])}")
    print(f"pictures: {sum(f.stat().st_size for f in (OUT / 'library').iterdir()) / 1e6:.1f} MB; {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()

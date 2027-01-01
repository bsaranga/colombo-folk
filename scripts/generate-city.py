#!/usr/bin/env python3
"""Put generated buildings on their real plots, for the 3D city at /city.

in:   data/region/ (see extract-features.py), data/landmarks.json,
      3d-experiments/generator, 3d-experiments/landmarks and the pictures in 3d-experiments/viewer/library
out:  web/wwwroot/city/tiles/<column>-<row>.glb   buildings, in squares of TILE metres
      web/wwwroot/city/landmarks/<name>-<level>.glb   the landmarks, "near" and "far"
      web/wwwroot/city/ground.glb                 sea, land, water, roads and trees
      web/wwwroot/city/library/                   the pictures these need
      web/Data/city.json                          what there is, for the server

    python3 scripts/generate-city.py                                  Fort and Pettah
    python3 scripts/generate-city.py --within 6.90,79.85,6.92,79.87   south,west,north,east

Buildings are at the generator's lowest level of detail. plots.py decides what stands on each
footprint. Landmarks are modelled by hand, see 3d-experiments/landmarks.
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
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import Polygon, box
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parent.parent
GENERATOR = ROOT / "3d-experiments" / "generator"
LIBRARY = ROOT / "3d-experiments" / "viewer" / "library"
OUT, INDEX = ROOT / "web" / "wwwroot" / "city", ROOT / "web" / "Data" / "city.json"
sys.path[:0] = [str(GENERATOR), str(GENERATOR.parent / "landmarks"), str(ROOT / "scripts")]

from geo_transform import wgs84_to_utm44  # noqa: E402
import make as landmark  # noqa: E402
from mesh import Mesh  # noqa: E402
from plots import Plot, Plots, recipe as recipe_for  # noqa: E402

FORT_AND_PETTAH = (6.9285, 79.8385, 6.9420, 79.8620)
TILE = 250
MARGIN = 900               # metres around the area where the ground has all its detail
DETAIL = {"tolerance": .3, "smallest": 4, "detail": 2,
          "roads": {"trunk", "primary", "secondary", "tertiary", "local", "construction", "service", "foot"}}


def modern(road):
    """Motorways, and the elevated roads still being built: on the map in the air, here they would lie on the houses."""
    return road["highway"].startswith("motorway") or road["highway"] == "construction" and road.get("bridge", "no") != "no"


# --- buildings --------------------------------------------------------------------------------
def make_tile(job):
    """One square of the city. Runs in its own process. Points are metres from the square's middle."""
    from building import Building
    from recipe import BadRecipe, fill
    name, (east, north), recipes = job
    tile, problems = Mesh(), []
    for recipe, (e, n) in recipes:
        try:
            made = Building(fill(recipe), "far").mesh
        except BadRecipe as problem:
            problems.append(f"{recipe['name']}: {problem}")
            continue
        turn = math.radians(180 - recipe["place"]["bearing"])            # unturned, the entrance faces south
        c, s = math.cos(turn), math.sin(turn)
        spin = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
        for material, pieces in made.pieces.items():
            for at, normal, uv, colour, index in pieces:
                tile.add(material, at @ spin + (e - east, n - north, 0), normal @ spin, uv, colour, index)
    data = tile.glb(name, {})
    (OUT / "tiles" / f"{name}.glb").write_bytes(data)
    return name, {m: sum(len(p[4]) for p in pieces) for m, pieces in tile.pieces.items()}, len(data), problems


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


def stop_at(walls, surface):
    """Driveways and paths end at the walls of landmarks: the map's may run under what stands there today."""
    for groups in surface.roads.values():
        for (_, group, *_), lines in groups.items():
            if group in ("service", "foot"):
                cut = shapely.difference(np.array(lines, dtype=object), walls)
                lines[:] = [g for g in shapely.get_parts(cut) if g.length > 3]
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


def plan_buildings(within, frame, region, maps, project):
    """[(recipe, spot)] for the generator, the landmarks, and the ground those take."""
    import layouts
    ground = lambda lat, lon: tuple(a - b for a, b in zip(wgs84_to_utm44(lat, lon), (frame.origin_e, frame.origin_n)))
    found = layouts.map_buildings()
    on_map = lambda name: shapely.affinity.translate(found[name][0], -frame.origin_e, -frame.origin_n).simplify(.3)
    by_hand = {r["plan"]["source"]: r for r in (json.loads(p.read_text()) for p in sorted((GENERATOR / "recipes").glob("*.json"))) if r["plan"].get("source", "").startswith("osm:")}

    marks, shapes = plan_landmarks(maps, project, ground)
    taken = {name for name in shapes if "osm:" + name not in by_hand}
    walls = shapely.union_all([m[4] for m in marks])
    standing = shapely.STRtree([shapes[name] for name in taken] + [m[4] for m in marks])
    surface = stop_at(walls, maps.Ground(project, region, modern))
    plots = Plots(surface, surface.at(DETAIL))

    frame_box = box(*ground(*within[:2]), *ground(*within[2:]))
    for name, (area, tags) in found.items():
        if not 20 < area.area < 30000 or name in taken:
            continue
        shape = on_map(name)
        if not frame_box.contains(shape.centroid) or any(shape.intersection(standing.geometries[i]).area > .1 * shape.area for i in standing.query(shape)):
            continue
        if "osm:" + name in by_hand:
            plots.out.append(Plot(name, shape))
            continue
        plots.add(name, shape, tags, layouts.number(tags.get("building:levels")) or 0, layouts.number(tags.get("height")) or 0)

    plots.finish()
    recipes, near = [], shapely.STRtree([p.shape for p in plots.out])
    to_utm = lambda shape: shapely.affinity.translate(shape, frame.origin_e, frame.origin_n)
    modelled = {about.get("building") for about in landmark.LANDMARKS.values()}
    for b in json.loads((ROOT / "web" / "Data" / "buildings.json").read_text()):       # from the studio, without a model of its own
        if "plot" in b and b["slug"] not in modelled:
            plots.out.append(Plot(b["slug"], shapes[b["slug"]], "grand", more={"height": {"floors": max(1, min(6, round(b.get("height", 14) / 4.5)))}}))
    for i, plot in enumerate(plots.out):
        others = [plots.out[k] for k in near.query(plot.shape, "dwithin", 1) if k != i]
        touching = [o.shape for o in others if o.floors >= plot.floors - 1]                # above a much lower neighbour, a wall has windows
        recipe = by_hand.get("osm:" + plot.name) or recipe_for(plot, found.get(plot.name.split("-")[0], (None, {}))[1], touching, layouts, to_utm)
        recipes.append((recipe, ground(recipe["place"]["lat"], recipe["place"]["lon"])))
    print(f"{plots.cut} footprints cut back from roads and rails; {len(plots.left_out)} left out: " + ", ".join(f"{n} ({why})" for n, why in plots.left_out[:12]))
    return recipes, marks, walls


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


def make_ground(job):
    maps = importlib.import_module("generate-map")
    _, region, project = maps.survey()
    window, walls, mesh, count = box(*job[0]), job[1], Mesh(), 0
    ground = stop_at(walls, maps.Ground(project, region, modern))
    for level, place in ((maps.LEVELS[0], region.buffer(60).difference(window)), (DETAIL, window)):
        for colour, shape in layers(ground.at(level)):
            count += 1                                    # the browser paints them in this order
            flat(mesh, f"{count:03}-{colour}", shape.intersection(place))
    trees(mesh, [p for p in ground.trees if window.contains(p) and p.distance(walls) > 3])
    data = mesh.glb("ground", {})
    (OUT / "ground.glb").write_bytes(data)
    return mesh.triangle_count(), len(data)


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
    parser.add_argument("--within", type=lambda text: tuple(map(float, text.split(","))), default=FORT_AND_PETTAH, help="south,west,north,east in degrees")
    within = parser.parse_args().within
    started, maps = time.time(), importlib.import_module("generate-map")
    frame, region, project = maps.survey()
    recipes, marks, walls = plan_buildings(within, frame, region, maps, project)

    west, south = (math.floor(v / TILE) * TILE for v in region.bounds[:2])
    square = lambda e, n: (int((e - west) // TILE), int((n - south) // TILE))
    tiles = defaultdict(list)
    for recipe, spot in recipes:
        tiles[square(*spot)].append((recipe, spot))
    jobs = [(f"{c}-{r}", (west + (c + .5) * TILE, south + (r + .5) * TILE), what) for (c, r), what in sorted(tiles.items())]

    if OUT.exists():
        shutil.rmtree(OUT)                                # everything in it is made here
    (OUT / "tiles").mkdir(parents=True)
    (OUT / "landmarks").mkdir()
    spots = np.array([spot for _, spot in recipes])
    with ProcessPoolExecutor(6) as pool:
        ground = pool.submit(make_ground, ((*(spots.min(0) - MARGIN), *(spots.max(0) + MARGIN)), walls))
        models = pool.map(make_landmark, [(slug, level, plot) for slug, _, plot, _, _ in marks for level in landmark.LEVELS])
        done, models = list(pool.map(make_tile, jobs)), list(models)
        ground = ground.result()
    edge = [(round(e), round(n)) for e, n in orient(region.convex_hull.buffer(-200).simplify(20)).exterior.coords]
    used = Counter()
    for _, materials, _, problems in done:
        used.update(materials)
        for problem in problems:
            print("left out", problem)
    for _, materials, _, _ in models:
        used.update(materials)
    tall = {name: round(top, 1) for name, _, _, top in models}
    INDEX.write_text(json.dumps({"tile": TILE, "west": west, "south": south, "edge": edge, "buildings": len(recipes) + len(marks), "tiles": [name for name, *_ in done],
                                 "landmarks": [{"name": slug, "href": href, "east": round(e, 1), "north": round(n, 1), "faces": landmark.LANDMARKS[slug]["faces"], "top": tall[slug + "-near"],
                                                "radius": round(max(math.hypot(*p) for p in plot), 1)} for slug, (e, n), plot, href, _ in marks],
                                 "materials": copy_pictures(used)}, indent=1) + "\n")
    weight = lambda things: f"{sum(sum(t[1].values()) for t in things):,} triangles, {sum(t[2] for t in things) / 1e6:.1f} MB"
    print(f"{len(recipes)} buildings in {len(done)} tiles: {weight(done)}")
    print(f"{len(marks)} landmarks: near {weight(models[::2])}; far {weight(models[1::2])}")
    print(f"ground: {ground[0]:,} triangles, {ground[1] / 1e6:.1f} MB")
    print(f"pictures: {sum(f.stat().st_size for f in (OUT / 'library').iterdir()) / 1e6:.1f} MB; {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()

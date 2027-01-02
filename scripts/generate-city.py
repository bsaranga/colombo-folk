#!/usr/bin/env python3
"""Build the 3D city: its first buildings on their parcels, the landmarks, and the ground.

in:   web/Data/land.json (see generate-land.py), data/hotspots.json, data/blocks.json, data/districts.json,
      data/placed.json (which plots get a model of 3d-experiments/viewer/models), data/region/ (see extract-features.py and extract-relief.py), data/landmarks.json,
      3d-experiments/generator, 3d-experiments/landmarks and the pictures in 3d-experiments/viewer/library
out:  web/wwwroot/city/tiles/<column>-<row>.glb     buildings with their windows, in squares of TILE metres
      web/wwwroot/city/masses/<column>-<row>.glb    the same as bare walls and roofs, in squares of BLOCK metres
      web/wwwroot/city/ground/<column>-<row>-*.webp streets, water and cover, in squares of BLOCK metres, see terrain.py
      web/wwwroot/city/ground/<column>-<row>.glb    railways and bridges
      web/wwwroot/city/ground/whole-*.webp          the whole ground with little detail
      web/wwwroot/city/plants/<column>-<row>-*.bin  trees and undergrowth
      web/wwwroot/city/heights.bin                  the lie of the land, and which cells of it lie inside the region
      web/wwwroot/city/ground/edge.glb              the cells that the edge of the region cuts through
      web/wwwroot/city/landmarks/<name>-<level>.glb   the landmarks, "near" and "far"
      web/wwwroot/city/models/<name>-<level>.glb    the models that stand in several places
      web/wwwroot/city/library/                     the pictures these need
      web/Data/city.json                            what there is, for the server

    python3 scripts/generate-city.py                                  the whole city
    python3 scripts/generate-city.py --within 6.90,79.85,6.92,79.87   buildings of a part: south,west,north,east

seeds.py decides what stands where, and terrain.py what the land around it looks like. Landmarks are modelled by hand, see 3d-experiments/landmarks.
"""
from __future__ import annotations

import argparse
import importlib
import json
import math
import shutil
import sys
import tempfile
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
LAND, DISTRICTS, PLACED = ROOT / "web" / "Data" / "land.json", ROOT / "data" / "districts.json", ROOT / "data" / "placed.json"
MODELS = ROOT / "3d-experiments" / "viewer" / "models"
sys.path[:0] = [str(GENERATOR), str(GENERATOR.parent / "landmarks"), str(ROOT / "scripts")]

from geo_transform import wgs84_to_utm44  # noqa: E402
import make as landmark  # noqa: E402
from geometry import triangles  # noqa: E402
from mesh import WHITE, Mesh  # noqa: E402
import seeds  # noqa: E402
import terrain  # noqa: E402

TILE, BLOCK = 250, 1000
MAIN = ("trunk", "primary", "secondary")
ROOM = 4                   # metres that stay free around a landmark or a model
KERB = .2                  # metres that the paving of a model lies above the ground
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


def foundation(outline, deep):
    """Stone walls below a building, for where the ground falls away under it: (corners, normals, places in the picture, triangles)."""
    points = np.asarray(outline, float)
    a, b = points, np.roll(points, -1, 0)
    along = b - a
    long = np.maximum(np.hypot(*along.T), .01)[:, None]
    out = np.column_stack([along[:, 1], -along[:, 0]]) / long
    a, b = a + (out - along / long) * .12, b + (out + along / long) * .12
    at = np.stack([np.column_stack([a, np.full(len(a), -deep)]), np.column_stack([b, np.full(len(a), -deep)]), np.column_stack([b, np.full(len(a), .04)]), np.column_stack([a, np.full(len(a), .04)])], 1).reshape(-1, 3)
    uv = np.stack([np.column_stack([0 * long, 0 * long]), np.column_stack([long, 0 * long]), np.column_stack([long, 0 * long + deep]), np.column_stack([0 * long, 0 * long + deep])], 1).reshape(-1, 2) / 3
    first = np.arange(len(a))[:, None] * 4
    return at, np.repeat(np.column_stack([out, np.zeros(len(a))]), 4, 0), uv, np.concatenate([first + (0, 1, 2), first + (0, 2, 3)])


def make_tile(job):
    """One square of the city. Runs in its own process. Points are metres from the square's middle.
    Returns its name, triangles by material, size, what went wrong, and its buildings as masses."""
    from building import Building
    from recipe import BadRecipe, fill
    name, (east, north), recipes = job
    tile, masses, problems = Mesh(), [], []
    for recipe, (e, n), (floor, deep) in recipes:
        try:
            full = fill(recipe)
        except BadRecipe as problem:
            problems.append(f"{recipe['name']}: {problem}")
            continue
        turn = math.radians(180 - recipe["place"]["bearing"])            # unturned, the entrance faces south
        c, s = math.cos(turn), math.sin(turn)
        spin, put = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]), (e - east, n - north, floor)
        if recipe["type"] != "canopy":
            at, normal, uv, index = foundation(recipe["plan"]["outline"], deep)
            tile.add("stone", at + put, normal, uv, np.ones(3), index)
            masses.append((at + put, normal, uv, np.tile(average("stone") * SHADE, (len(at), 1)), index))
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
    surface.roads = {level: dict(groups) for level, groups in surface.roads.items()}          # plain, to send to other processes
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


def place_models(plots, water, taken):
    """[(model, its middle, the compass direction of its front, the ground it takes)], on the plots that data/placed.json gives it."""
    about, plots, out = json.loads((MODELS / "index.json").read_text())["buildings"], {p["id"]: p for p in plots}, []
    shapely.prepare(water)
    for model, names in json.loads(PLACED.read_text()).items():
        for name in names:
            if name not in plots:
                raise SystemExit(f"{PLACED.name} puts {model} on {name}, which is not a plot that may be built on.")
            found = seeds.site(plots[name], about[model]["plot"], water, shapely.STRtree(taken + [m[3] for m in out]))
            if not found:
                raise SystemExit(f"{PLACED.name}: {model} does not fit on {name}.")
            ground, middle, faces = found
            out.append((model, middle, faces, ground))
    return out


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
    models = place_models(plots, shapely.union_all([surface.sea, surface.inland, surface.river]), list(shapely.buffer(taken, ROOM)))
    taken += [m[3] for m in models]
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
    return City(region, list(zip(recipes, spots)), walls, marks, models, yards, drawing, surface)


@dataclass
class City:
    region: object
    recipes: list              # [(recipe for the generator, where its middle is)]
    walls: list                # the ground each of them takes
    marks: list                # the landmarks, see plan_landmarks
    models: list               # what stands in several places, see place_models
    yards: object              # land that is built on
    drawing: object            # streets, water and greens with all their detail
    surface: object            # the Ground it was drawn from


# --- the ground -------------------------------------------------------------------------------
PAINTER = None                                            # in each process, see terrain.py


def learn_ground(painter):
    global PAINTER
    PAINTER = painter


def ribbon(line, wide):
    """Left and right edge of a band along these points, and how far along each point is."""
    line = np.asarray(line, float)
    ahead = np.gradient(line, axis=0)
    side = np.column_stack([-ahead[:, 1], ahead[:, 0]]) / np.maximum(np.hypot(*ahead.T), 1e-6)[:, None] * wide / 2
    return line + side, line - side, np.concatenate([[0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])


def strip(mesh, material, a, b, v, across, normal, colour=(1, 1, 1)):
    """A band between two rows of points in space."""
    count = len(a)
    first = np.arange(count - 1)[:, None]
    index = np.concatenate([first + (0, count, count + 1), first + (0, count + 1, 1)])
    turned = np.cross(b[0] - a[0], b[1] - a[0]) @ np.broadcast_to(normal, a.shape)[0] < 0
    uv = np.concatenate([np.column_stack([np.zeros(count), v]), np.column_stack([np.full(count, across), v])])
    mesh.add(material, np.concatenate([a, b]), np.tile(np.broadcast_to(normal, a.shape), (2, 1)), uv, np.array(colour), index[:, ::-1] if turned else index)


def rails_and_bridges(painter, west, south):
    """What lies on the ground of one square. Points are metres from its middle."""
    mesh, land, middle = Mesh(), painter.terrain, (west + BLOCK / 2, south + BLOCK / 2)
    lifted = lambda points, z: np.column_stack([points - middle, z])
    window = box(west, south, west + BLOCK, south + BLOCK)
    for i in painter.track_tree.query(window, "intersects"):
        for line in shapely.get_parts(painter.tracks[i].intersection(window)):
            if line.geom_type == "LineString" and line.length > 2:
                left, right, v = ribbon(shapely.get_coordinates(line.segmentize(10)), 4)
                strip(mesh, "track", lifted(left, land.height.at(left) + .2), lifted(right, land.height.at(right) + .2), v / 4, 1, (0, 0, 1))
    for pad, level, drop in land.terraces:
        if window.contains(shapely.Point(pad.centroid)):
            for part in shapely.get_parts(pad):
                part = orient(part)
                at, normal, uv, index = foundation(np.asarray(part.exterior.coords)[:-1] - middle, drop + 1.5)
                mesh.add("stone", at + (0, 0, level), normal, uv, np.ones(3), index)
                mesh.area("stone", part, lambda p: (p[0] - middle[0], p[1] - middle[1], level + .03), lambda p: (p[0] / 3, p[1] / 3), np.ones(3))
    for line, wide, rail in painter.crossings(west, south):
        wall, high = .35, .45 if rail else .95
        rows = {}
        for name, width in (("edge", wide + 2 * wall), ("road", wide)):
            left, right, v = ribbon(line, width)
            rows[name] = left, right
        arch = terrain.LOWEST + .35 + min(1.1, v[-1] / 60) * np.sin(np.linspace(0, math.pi, len(v)))
        side = (rows["edge"][0] - rows["edge"][1]) / (wide + 2 * wall)
        strip(mesh, "track" if rail else "stone", lifted(rows["road"][0], arch), lifted(rows["road"][1], arch), v / (4 if rail else 3), 1 if rail else wide / 3, (0, 0, 1), (1, 1, 1) if rail else (.95, .9, .82))
        if rail:
            strip(mesh, "stone", lifted(rows["road"][0], arch - .03), lifted(rows["road"][1], arch - .03), v / 3, wide / 3, (0, 0, 1))
        for k, s in ((0, 1), (1, -1)):
            outer, inner = rows["edge"][k], rows["road"][k]
            strip(mesh, "stone", lifted(outer, arch * 0 - 1.5), lifted(outer, arch + high), v / 3, 1.2, np.column_stack([side * s, 0 * v]))
            strip(mesh, "stone", lifted(outer, arch + high), lifted(inner, arch + high), v / 3, .12, (0, 0, 1))
            strip(mesh, "stone", lifted(inner, arch + high), lifted(inner, arch), v / 3, .3, np.column_stack([-side * s, 0 * v]))
    return mesh


DEPTH = 6                                                 # metres below the water: the side of the land, where the region ends


def land_edge(land):
    """The land ends sharply at the edge of the region. Returns which cells of the grid of heights lie inside, and a mesh of
    the parts of those it cuts through, with the side of the land: one material for each square, metres from its middle."""
    step, half, region, mesh = terrain.STEP, terrain.HALF, land.region, Mesh()
    count = 2 * half // step
    west, south = (v * step - half for v in np.meshgrid(np.arange(count), np.arange(count)))
    cells = shapely.box(west, south, west + step, south + step)
    shapely.prepare(region)
    whole = shapely.covers(region, cells)
    gy, gx = np.gradient(land.height.values, step)
    slopes = [terrain.Grid(-half, -half, step, g) for g in (gx, gy)]
    for j, i in zip(*np.nonzero(shapely.intersects(region, cells) & ~whole)):
        w, s = west[j, i], south[j, i]
        name = f"{i * step // BLOCK}-{j * step // BLOCK}"
        middle = np.floor((np.array([w, s]) + half) / BLOCK) * BLOCK - half + BLOCK / 2
        for corners in (((0, 0), (1, 0), (1, 1)), ((0, 0), (1, 1), (0, 1))):                          # as the browser draws them
            inside = region.intersection(Polygon([(w + x * step, s + y * step) for x, y in corners]))
            for part in shapely.get_parts(inside):
                found = triangles(part)
                if not found:
                    continue
                at = np.array(found).reshape(-1, 2)
                normal = np.column_stack([-slopes[0].at(at), -slopes[1].at(at), np.ones(len(at))])
                mesh.add(name, np.column_stack([at - middle, land.height.at(at)]), normal / np.linalg.norm(normal, axis=1, keepdims=True), 0 * at, WHITE, np.arange(len(at)))
                ring = np.array(orient(part).exterior.coords)
                for a, b in zip(ring[:-1], ring[1:]):
                    long = math.hypot(*(b - a))
                    if long > 1e-6 and region.exterior.distance(shapely.Point((a + b) / 2)) < 1e-6:
                        top, line = land.height.at([a, b]), np.array([a, b]) - middle
                        side = [(*line[0], -DEPTH), (*line[1], -DEPTH), (*line[1], top[1]), (*line[0], top[0])]
                        mesh.add(name, side, [((b - a)[1] / long, -(b - a)[0] / long, 0)] * 4, np.zeros((4, 2)), WHITE, [(0, 1, 2), (0, 2, 3)])
    return whole, mesh


def make_ground(job):
    """One large square of the ground. Returns its name, what there is of it, how many plants, and its size."""
    name, west, south = job
    streets, water, cover, trees, under = PAINTER.square(west, south)
    there, files = {"ground"}, []

    def save(path, data):
        (OUT / path).write_bytes(data)
        files.append(len(data))

    def picture(path, image, quality):
        image.save(OUT / path, quality=quality, method=6)
        files.append((OUT / path).stat().st_size)
    picture(f"ground/{name}-streets.webp", streets, 93)
    picture(f"ground/{name}-cover.webp", cover, 92)
    if water:
        picture(f"ground/{name}-water.webp", water, 88)
        there.add("water")
    things = rails_and_bridges(PAINTER, west, south)
    if things.pieces:
        save(f"ground/{name}.glb", things.glb(name, {}))
        there.add("things")
    for kind, plants in (("trees", trees), ("under", under)):
        if len(plants):
            save(f"plants/{name}-{kind}.bin", plants.tobytes())
            there.add(kind)
    return name, there, (len(trees), len(under)), sum(files), list(things.pieces)


def make_whole(_):
    streets, water, cover, swell, tones = PAINTER.whole()
    for name, image in {"streets": streets, "water": water, "cover": cover, "tones": tones}.items():
        image.save(OUT / "ground" / f"whole-{name}.webp", quality=88, method=6)
    swell.save(OUT / "ground" / "whole-swell.avif", quality=78, subsampling="4:4:4", speed=5)


# --- everything ---------------------------------------------------------------------------------
def copy_pictures(used):
    """The pictures of these materials. Returns what the browser needs to know about each."""
    rules = json.loads((LIBRARY / "materials.json").read_text())
    about = {name: {"pictures": rules["cutouts"].get(name, name), "kind": "cutout" if name in rules["cutouts"] else "stain" if name in rules["stains"] else "plain"} for name in sorted(used)}
    (OUT / "library").mkdir()
    for pictures in {a["pictures"] for a in about.values()}:
        for file in ("base.webp", "orm.webp", "normal.avif"):
            shutil.copy(LIBRARY / f"{pictures}_{file}", OUT / "library")
    for file in ("sky.hdr", "ground_base.webp", "ground_relief.avif", "waves.avif", "plants.glb", "plants_near.webp", "plants_far.webp", "plants_far_normal.webp"):
        shutil.copy(LIBRARY / file, OUT / "library")
    return about


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--within", type=lambda text: tuple(map(float, text.split(","))), help="south,west,north,east in degrees")
    within = parser.parse_args().within
    started, maps = time.time(), importlib.import_module("generate-map")
    with ProcessPoolExecutor(6) as pool:
        city = plan_city(maps, within, pool)
        region, marks, placed = city.region, city.marks, city.models
        west, south = (math.floor(v / BLOCK) * BLOCK for v in region.bounds[:2])
        middle = lambda c, r, size: (west + (c + .5) * size, south + (r + .5) * size)
        plots = [(Polygon(p["outline"][0], p["outline"][1:]), p["district"]) for p in read_land()]
        land = terrain.Terrain(city.surface, region, city.walls, [m[4] for m in marks] + [m[3] for m in placed], plots)
        tiles = defaultdict(list)
        for (recipe, (e, n)), wall in zip(city.recipes, city.walls):
            front = recipe["plan"]["front"]
            stand = land.stand(np.array(recipe["plan"]["outline"]) + (e, n), [front] if isinstance(front, int) else front)
            tiles[int((e - west) // TILE), int((n - south) // TILE)].append((recipe, (e, n), stand))

        if OUT.exists():
            shutil.rmtree(OUT)                            # everything in it is made here
        for folder in ("tiles", "masses", "ground", "plants", "landmarks"):
            (OUT / folder).mkdir(parents=True)
        models = pool.map(make_landmark, [(slug, level, plot) for slug, _, plot, _, _ in marks for level in landmark.LEVELS])
        done = list(pool.map(make_tile, [(f"{c}-{r}", middle(c, r, TILE), what) for (c, r), what in sorted(tiles.items())]))
        blocks = defaultdict(list)
        for (c, r), (name, *_, pieces) in zip(sorted(tiles), done):
            block = c * TILE // BLOCK, r * TILE // BLOCK
            blocks[block].append((name, np.subtract(middle(c, r, TILE), middle(*block, BLOCK)), pieces))
        masses = list(pool.map(make_masses, [(f"{c}-{r}", what) for (c, r), what in sorted(blocks.items())]))
        models = list(models)
    count = 2 * terrain.HALF // BLOCK
    with tempfile.TemporaryDirectory() as folder:
        land.share(folder)
        painter = terrain.Painter(land)
        touched = [(c, r) for c in range(count) for r in range(count) if region.intersects(box(west + c * BLOCK, south + r * BLOCK, west + (c + 1) * BLOCK, south + (r + 1) * BLOCK))]
        with ProcessPoolExecutor(6, initializer=learn_ground, initargs=(painter,)) as pool:
            whole = pool.submit(make_whole, None)
            ground = list(pool.map(make_ground, [(f"{c}-{r}", west + c * BLOCK, south + r * BLOCK) for c, r in touched]))
            whole.result()
    (OUT / "models").mkdir()
    about, standing = json.loads((MODELS / "index.json").read_text())["buildings"], defaultdict(list)
    for (model, (e, n), faces, _), up in zip(placed, land.levels[len(marks):]):
        standing[model].append({"east": round(e, 1), "north": round(n, 1), "up": round(up + KERB, 2), "faces": round(faces, 1)})
    for model in standing:
        for level in about[model]["levels"]:
            shutil.copy(MODELS / f"{model}-{level}.glb", OUT / "models")
    inside, rim = land_edge(land)
    (OUT / "heights.bin").write_bytes(np.round(land.height.values * 100).astype("<i2").tobytes() + np.packbits(inside.ravel(), bitorder="little").tobytes())
    (OUT / "ground" / "edge.glb").write_bytes(rim.glb("edge", {}, pictures=False))
    having = lambda what: [name for name, there, *_ in ground if what in there]

    edge = [(round(e), round(n)) for e, n in orient(region.convex_hull.buffer(-200).simplify(20)).exterior.coords]
    used = Counter()
    for _, materials, _, problems, _ in done:
        used.update(materials)
        for problem in problems:
            print("left out", problem)
    for _, materials, _, _ in models:
        used.update(materials)
    for *_, materials in ground:
        used.update(materials)
    tall = {name: round(top, 1) for name, _, _, top in models}
    INDEX.write_text(json.dumps({"tile": TILE, "block": BLOCK, "west": west, "south": south, "edge": edge, "buildings": len(city.recipes) + len(marks) + len(placed), "tiles": [name for name, *_ in done],
                                 "masses": [f"{c}-{r}" for c, r in sorted(blocks)], "ground": having("ground"), "water": having("water"), "things": having("things"), "trees": having("trees"), "under": having("under"),
                                 "heights": {"step": terrain.STEP, "count": len(land.height.values)},
                                 "layers": json.loads((LIBRARY / "materials.json").read_text())["ground"]["sizes"], "plants": json.loads((LIBRARY / "plants.json").read_text()),
                                 "landmarks": [{"name": slug, "href": href, "east": round(e, 1), "north": round(n, 1), "up": round(up, 2), "faces": landmark.LANDMARKS[slug]["faces"], "top": tall[slug + "-near"],
                                                "radius": round(max(math.hypot(*p) for p in plot), 1)} for (slug, (e, n), plot, href, _), up in zip(marks, land.levels)],
                                 "models": [{"name": model, "levels": about[model]["levels"], "at": at} for model, at in standing.items()],
                                 "materials": copy_pictures(used)}, indent=1) + "\n")
    weight = lambda counts, sizes: f"{sum(counts):,} triangles, {sum(sizes) / 1e6:.1f} MB"
    models = [(sum(m[1].values()), m[2]) for m in models]
    print(f"{len(city.recipes)} buildings: {', '.join(f'{n} {kind}' for kind, n in Counter(r['type'] for r, _ in city.recipes).most_common())}")
    print(f"near, {len(done)} squares: {weight([sum(d[1].values()) for d in done], [d[2] for d in done])}; far, {len(masses)} squares: {weight(*zip(*masses))}")
    print(f"{len(marks)} landmarks: near {weight(*zip(*models[::2]))}; far {weight(*zip(*models[1::2]))}")
    print(f"models: {', '.join(f'{len(at)} {model}' for model, at in standing.items())}")
    grown = [sum(g[2][i] for g in ground) for i in (0, 1)]
    print(f"ground: {len(ground)} squares, {grown[0]:,} trees, {grown[1]:,} smaller plants, {sum(g[3] for g in ground) / 1e6:.1f} MB; up to {land.height.values.max():.0f} m high")
    print(f"pictures: {sum(f.stat().st_size for f in (OUT / 'library').iterdir()) / 1e6:.1f} MB; {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()

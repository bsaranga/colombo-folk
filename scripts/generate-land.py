#!/usr/bin/env python3
"""Divide the land of the region: plots between the streets, and parcels in them.

in:   data/districts.json   what the studio keeps: districts, and how each is divided
      data/region/, data/landmarks.json, web/Data/buildings.json
out:  web/Data/land.json    plots, the parcels in them, and the boundaries the map suggests

    python3 scripts/generate-land.py            measure the plots again, then divide them
    python3 scripts/generate-land.py --parcels    only what changed in districts.json

The same settings always give the same parcels. The rules are in land.py.
"""
from __future__ import annotations

import argparse
import importlib
import json
import math
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import shapely
from shapely.geometry import LineString, Polygon

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import land  # noqa: E402
from geo_transform import wgs84_to_utm44  # noqa: E402

DISTRICTS, LAND = ROOT / "data" / "districts.json", ROOT / "web" / "Data" / "land.json"
MANY = 60                  # plots; from here on it is worth starting more processes


def rounded(line, digits=2):
    return [[round(x, digits), round(y, digits)] for x, y in line.coords]


def ring(line, digits=2):
    return rounded(line, digits)[:-1]


def measure():
    """The plots as the map has them, without districts or parcels."""
    maps = importlib.import_module("generate-map")
    frame, region, project = maps.survey()
    ground, footprints = maps.Ground(project, region), {f["id"]: project(f) for f in maps.load("footprints")}
    marks = [(lm["name"], shapely.union_all([footprints[part["osm"]] for part in lm["parts"]])) for lm in json.loads((ROOT / "data" / "landmarks.json").read_text())]
    for b in json.loads((ROOT / "web" / "Data" / "buildings.json").read_text()):
        if "osm" in b:
            marks.append((b["name"], footprints[b["osm"]]))
        elif "plot" in b:
            e, n = (v - o for v, o in zip(wgs84_to_utm44(b["lat"], b["lon"]), (frame.origin_e, frame.origin_n)))
            marks.append((b["name"], Polygon([(x + e, y + n) for x, y in b["plot"]])))
    plots = [{
        "id": p.id, "at": p.at, "area": round(p.shape.area),
        "outline": [ring(r) for r in (p.shape.exterior, *p.shape.interiors)],
        "fronts": [rounded(line) for line in p.fronts],
        "kept": [{"name": name, "outline": ring(shape.exterior)} for name, shape in p.kept],
        "district": None, "cut": None, "parcels": [],
    } for p in land.plots(maps, ground, land.Streets(maps, project), marks)]
    suggested, names = [], {s["boundary"]: s["name"] for s in json.loads(maps.SUBURBS.read_text())}
    for f in maps.load("suburbs"):
        if f["id"] not in names:
            continue        # only a sliver of it is inside the region
        shape = max(shapely.get_parts(project(f)), key=lambda p: p.area).simplify(6)
        suggested.append({"name": names[f["id"]], "outline": [[round(v, 6) for v in frame.wgs84(*c)] for c in shape.exterior.coords[:-1]]})
    return {"originE": frame.origin_e, "originN": frame.origin_n, "labels": {}, "plots": plots, "suggested": sorted(suggested, key=lambda s: s["name"])}


def assign(plots, districts, origin):
    """A plot belongs to the district that covers most of it, the smallest if there are several.
    Returns where the name of each district fits best."""
    areas = []
    for d in districts:
        shape = Polygon([(e - origin[0], n - origin[1]) for e, n in (wgs84_to_utm44(*c) for c in d["outline"])])
        areas.append((shape if shape.is_valid else shape.buffer(0), d["slug"]))
    areas.sort(key=lambda a: a[0].area)
    for p in plots:
        shape = Polygon(p["outline"][0])
        p["district"] = next((slug for area, slug in areas if area.intersects(shape) and area.intersection(shape).area > .5 * shape.area), None)
    return {slug: label(area, [p["at"] for p in plots if p["district"] == slug]) for area, slug in areas}


def label(area, spots):
    """The plot in the thick of the others; a district may also cover water or one vast yard."""
    if not spots:
        return rounded(area.representative_point())[0]
    middle = [statistics.median(axis) for axis in zip(*spots)]
    return min(spots, key=lambda spot: math.dist(spot, middle))


def divide(job):
    plot, (front, deep, seed) = job
    shape = Polygon(plot["outline"][0], plot["outline"][1:])
    made = land.Plot(shape, [LineString(f) for f in plot["fronts"]], [(k["name"], Polygon(k["outline"])) for k in plot["kept"]], name=plot["id"])
    return [ring(p.exterior, 1) for p in land.cut(made, front, deep, seed)]


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--parcels", action="store_true")
    args.add_argument("--districts", type=Path, default=DISTRICTS)
    args.add_argument("--land", type=Path, default=LAND)
    args = args.parse_args()

    chosen = json.loads(args.districts.read_text()) if args.districts.exists() else {"districts": [], "plots": {}}
    world = json.loads(args.land.read_text()) if args.parcels and args.land.exists() else measure()
    plots = world["plots"]
    world["labels"] = assign(plots, chosen["districts"], (world["originE"], world["originN"]))
    wishes, jobs = {d["slug"]: d.get("parcels") for d in chosen["districts"]}, []
    for p in plots:
        wish = chosen["plots"][p["id"]] if p["id"] in chosen["plots"] else wishes.get(p["district"])
        cut = [wish["front"], wish["depth"], wish["seed"]] if wish else None
        if cut != p["cut"]:
            p["cut"], p["parcels"] = cut, []
            if cut:
                jobs.append((p, cut))
    if len(jobs) < MANY:
        results = map(divide, jobs)
    else:
        with ProcessPoolExecutor() as pool:
            results = list(pool.map(divide, jobs, chunksize=8))
    for (p, _), parcels in zip(jobs, results):
        p["parcels"] = parcels
    new = args.land.with_suffix(".new")
    new.write_text(json.dumps(world, separators=(",", ":"), ensure_ascii=False) + "\n")
    new.replace(args.land)
    lost = [name for name in chosen["plots"] if all(p["id"] != name for p in plots)]
    print(f"{len(plots)} plots, {sum(p['district'] is not None for p in plots)} of them in a district, {sum(len(p['parcels']) for p in plots)} parcels"
          + (f". No longer on the map: {', '.join(lost)}" if lost else ""))


if __name__ == "__main__":
    main()

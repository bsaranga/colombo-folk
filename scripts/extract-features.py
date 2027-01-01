#!/usr/bin/env python3
"""Sort the clipped OSM extract into the layers the map needs.

in:   data/region/clipped.osm.pbf, data/region/playable-area.geojson,
      data/landmarks.json, web/Data/buildings.json
out:  data/region/features/*.geojson   (WGS84, trimmed to the exact polygon)

Requires osmium-tool and shapely.
"""
from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import shapely
from shapely.geometry import Point, mapping, shape
from shapely.ops import polygonize, unary_union

ROOT = Path(__file__).resolve().parent.parent
REGION_DIR = ROOT / "data" / "region"
OUT = REGION_DIR / "features"

ROADS = {
    "motorway", "trunk", "primary", "secondary", "tertiary",
    "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link",
    "residential", "unclassified", "living_street", "service", "busway",
    "pedestrian", "footway", "path", "steps", "cycleway", "track",
    "construction",
}
WATERWAYS = {"river", "canal", "stream", "drain", "ditch"}

# (key, value) -> ground cover kind. First match wins.
GROUND = [
    ("natural", {"wetland"}, "wetland"),
    ("natural", {"beach", "sand"}, "sand"),
    ("natural", {"wood", "scrub"}, "wood"),
    ("landuse", {"forest", "orchard"}, "wood"),
    ("leisure", {"pitch", "track"}, "pitch"),
    ("leisure", {"park", "garden", "golf_course", "playground", "nature_reserve"}, "park"),
    ("landuse", {"grass", "meadow", "recreation_ground", "village_green", "greenery", "cemetery"}, "park"),
    ("natural", {"grassland"}, "park"),
    ("landuse", {"industrial", "container_terminal", "railway", "dock", "garages"}, "paved"),
    ("landuse", {"construction", "brownfield", "landfill"}, "bare"),
]
KEEP = {
    "roads": ("highway", "name", "lanes", "width", "oneway", "bridge", "layer", "junction"),
    "waterways": ("waterway", "name", "width"),
    "water": ("water", "name"),
    "rail": ("service", "bridge"),
    "places": ("place", "name"),
}


def osm_id(raw: str) -> str:
    """osmium numbers areas as way*2 or relation*2+1. Turn that back into w/r ids."""
    kind, number = raw[0], int(raw[1:])
    if kind != "a":
        return raw
    return f"r{(number - 1) // 2}" if number % 2 else f"w{number // 2}"


def read_osm():
    """Yield (id, tags, geometry) for every tagged object in the clipped extract."""
    proc = subprocess.Popen(
        ["osmium", "export", str(REGION_DIR / "clipped.osm.pbf"), "-f", "geojsonseq",
         "-x", "print_record_separator=false", "-u", "type_id"],
        stdout=subprocess.PIPE, text=True,
    )
    for line in proc.stdout:
        feature = json.loads(line)
        yield osm_id(feature["id"]), feature["properties"], shape(feature["geometry"])
    if proc.wait():
        sys.exit("osmium export failed — run scripts/clip-region.sh first")


def classify_ground(tags):
    for key, values, kind in GROUND:
        if tags.get(key) in values:
            return kind
    return None


def is_water(tags, geom):
    if tags.get("natural") != "water" and "water" not in tags and tags.get("waterway") != "dock":
        return False
    # "reservoir" is also used here for rooftop and utility tanks.
    small_tank = tags.get("water") == "reservoir" and geom.area < 5e-8  # ~600 m2
    return not small_tank and tags.get("covered") != "yes"


def underground(tags):
    return tags.get("tunnel") in {"yes", "culvert"} or tags.get("location") == "underground"


def split_land_and_sea(region, coastlines):
    """Cut the region along the coastline and label each piece land or sea.

    OSM draws natural=coastline with land on the left and water on the right, so
    every segment votes for the pieces on either side of it. This handles
    islands, breakwaters and harbour basins, not just one main shoreline.
    """
    cuts = unary_union([region.exterior, *coastlines])
    pieces = [p for p in polygonize(cuts) if region.contains(p.representative_point())]
    tree = shapely.STRtree(pieces)
    votes = [Counter() for _ in pieces]
    step = 1e-6  # ~0.1 m
    for line in coastlines:
        for (x0, y0), (x1, y1) in zip(line.coords, line.coords[1:]):
            length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
            if not length:
                continue
            nx, ny = -(y1 - y0) / length * step, (x1 - x0) / length * step
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            for side, sign in (("land", 1), ("sea", -1)):
                for i in tree.query(Point(mx + sign * nx, my + sign * ny), predicate="within"):
                    votes[i][side] += length
    land, sea = [], []
    for piece, vote in zip(pieces, votes):
        if not vote:
            sys.exit("a piece of the region touches no coastline: cannot tell land from sea")
        if min(vote["land"], vote["sea"]) > 0.02 * sum(vote.values()):
            print(f"warning: mixed coastline direction near {piece.representative_point()}")
        (land if vote["land"] > vote["sea"] else sea).append(piece)
    return unary_union(land), unary_union(sea)


def main():
    region = shape(json.loads((REGION_DIR / "playable-area.geojson").read_text())["geometry"])
    shapely.prepare(region)
    landmarks = json.loads((ROOT / "data" / "landmarks.json").read_text())
    buildings = json.loads((ROOT / "web" / "Data" / "buildings.json").read_text())
    wanted = {part["osm"] for lm in landmarks for part in lm["parts"]} | {b["osm"] for b in buildings if "osm" in b}

    layers = {k: [] for k in ("land", "water", "waterways", "ground", "roads", "rail", "trees", "places", "suburbs", "footprints")}
    coastlines = []

    def add(layer, oid, geom, /, **props):
        geom = geom if region.contains(geom) else geom.intersection(region)
        if not geom.is_empty:
            layers[layer].append({
                "type": "Feature", "id": oid, "properties": props,
                "geometry": mapping(shapely.set_precision(geom, 1e-7)),
            })

    def pick(layer, tags):
        return {k: tags[k] for k in KEEP[layer] if k in tags}

    for oid, tags, geom in read_osm():
        if not geom.intersects(region):
            continue
        area = geom.geom_type in ("Polygon", "MultiPolygon")
        line = geom.geom_type == "LineString"

        if line and tags.get("natural") == "coastline":
            coastlines.append(geom)
        if tags.get("highway") in ROADS and not underground(tags):
            # osmium exports closed ways twice. Only area=yes is really an area.
            if line and tags.get("area") != "yes" or area and tags.get("area") == "yes":
                add("roads", oid, geom, **pick("roads", tags))
        if line and tags.get("railway") == "rail" and not underground(tags):
            add("rail", oid, geom, **pick("rail", tags))
        if line and tags.get("waterway") in WATERWAYS and not underground(tags):
            add("waterways", oid, geom, **pick("waterways", tags))
        if area:
            if is_water(tags, geom):
                add("water", oid, geom, kind="inland", **pick("water", tags))
            elif tags.get("man_made") in {"breakwater", "pier", "quay"}:
                add("ground", oid, geom, kind="stone")
            elif kind := classify_ground(tags):
                add("ground", oid, geom, kind=kind)
            if tags.get("boundary") == "administrative" and tags.get("admin_level") == "9":
                add("suburbs", oid, geom, name=tags.get("name:en") or tags.get("name"))
            if oid in wanted:
                add("footprints", oid, geom)
        if geom.geom_type == "Point":
            if tags.get("natural") == "tree":
                add("trees", oid, geom)
            if tags.get("place") == "suburb":
                add("places", oid, geom, place="suburb", name=tags.get("name:en") or tags.get("name"))

    land, sea = split_land_and_sea(region, coastlines)
    add("land", "land", land)
    add("water", "sea", sea, kind="sea")

    missing = wanted - {f["id"] for f in layers["footprints"]}
    if missing:
        sys.exit(f"landmarks.json or buildings.json refers to OSM objects not in the region: {sorted(missing)}")

    OUT.mkdir(parents=True, exist_ok=True)
    for name, features in layers.items():
        path = OUT / f"{name}.geojson"
        path.write_text(json.dumps({"type": "FeatureCollection", "features": features},
                                   separators=(",", ":"), ensure_ascii=False) + "\n")
        print(f"{name:11}{len(features):6}  {path.stat().st_size / 1024:7.0f} KiB")


if __name__ == "__main__":
    main()

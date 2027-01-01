#!/usr/bin/env python3
"""Make the landmarks.

    python3 make.py                 all of them, for the viewer
    python3 make.py red-mosque      only these

Each is a function in kept.py or imagined.py that gets the level, "near" or "far", and its plot on the map, turned
so that the front looks towards -y. Its place is given to @landmark:

    osm=      the footprint on the map that it stands on
    building= or a building of web/Data/buildings.json with a plot
    faces=    the compass direction of its front, in degrees
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import imagined  # noqa: E402, F401
import kept  # noqa: E402, F401
from model import LANDMARKS  # noqa: E402

OUT = HERE.parent / "viewer" / "models" / "generated"
BUILDINGS = {b["slug"]: b for b in json.loads((HERE.parent.parent / "web" / "Data" / "buildings.json").read_text())}
LEVELS = {"near": 0, "far": 260}                          # from how many metres each is good enough


def plot_of(shape, faces):
    """(middle, corners as the model wants them) of a footprint in metres east and north."""
    import layouts
    box = shape.minimum_rotated_rectangle.centroid
    turn = math.radians(faces - 180)                      # a model's front looks south when it is not turned
    c, s = math.cos(turn), math.sin(turn)
    shape = shape.simplify(.4)
    corners = [((x - box.x) * c - (y - box.y) * s, (x - box.x) * s + (y - box.y) * c) for x, y in layouts.tidy(list(shape.exterior.coords))]
    return (box.x, box.y), corners


def plot_for(slug, found):
    """The plot of a landmark by itself. found: the footprints of layouts.map_buildings(). Outside those: a square."""
    from shapely.geometry import Polygon
    about = LANDMARKS[slug]
    if "building" in about:
        shape = Polygon(BUILDINGS[about["building"]]["plot"])
    else:
        shape = found[about["osm"]][0] if about["osm"] in found else Polygon([(0, 0), (60, 0), (60, 60), (0, 60)])
    return plot_of(shape, about["faces"])[1]


def build(slug, level, plot):
    return LANDMARKS[slug]["build"](level, plot).mesh


def main():
    import layouts
    found, index = layouts.map_buildings(), json.loads((OUT / "index.json").read_text())
    for slug in sys.argv[1:] or LANDMARKS:
        corners, entry = plot_for(slug, found), {"triangles": {}, "about": "landmark"}
        for level in LEVELS:
            mesh = build(slug, level, corners)
            low, high = mesh.bounds()
            (OUT / f"{slug}-{level}.glb").write_bytes(mesh.glb(slug, {}))
            entry["triangles"][level] = mesh.triangle_count()
            entry |= {"plot": [round(float(2 * max(-low[i], high[i])), 1) for i in (0, 1)], "top": round(float(high[2]), 1)}
        index["buildings"][slug] = entry
        print(f"{slug:28} {entry['plot'][0]:5.0f} x {entry['plot'][1]:4.0f} m, {entry['top']:3.0f} high   near {entry['triangles']['near']:6}  far {entry['triangles']['far']:5}")
    (OUT / "index.json").write_text(json.dumps(index, indent=1))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build a simple 3D model of each landmark and draw it as a guide to paint over.

in:   data/landmarks.json, data/region/features/footprints.geojson
out:  data/assets/guides/<name>.png and guides.json (scale, anchor and prompt)

Plans come from OpenStreetMap. Heights and details were judged from photographs, so
they are a likeness, not a survey. paint-guides.py turns the guides into pictures.

    landmark-guides.py [name ...]
"""
import json
import math
import sys
from pathlib import Path

import shapely
from shapely.affinity import rotate, scale, translate
from shapely.geometry import Polygon, box, shape
from shapely.ops import unary_union

from geo_transform import Frame
from solid import Model

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "assets" / "guides"
WORLD = json.loads((ROOT / "web" / "Data" / "world.json").read_text())
FRAME = Frame(WORLD["originE"], WORLD["originN"])
FOOTPRINTS = {
    f["id"]: shapely.transform(shape(f["geometry"]), lambda c: [FRAME.ground(x, y) for x, y in c]).buffer(0)
    for f in json.loads((ROOT / "data" / "region" / "features" / "footprints.geojson").read_text())["features"]}

GREEN, MAGENTA = ("#00b140", "bright green"), ("#e020d0", "bright magenta")
WHITE, DARK, TILE = "#f1ede2", "#4a4640", "#c4684a"
STONE, STONE_TOP = "#e6cd99", "#f0dfb6"


def plan(osm, turn, anchor=None):
    """A footprint in model directions, centred on the anchor."""
    geom = FOOTPRINTS[osm]
    c = anchor or geom.centroid
    geom = rotate(translate(geom, -c.x, -c.y), -turn, origin=(0, 0))
    return max(shapely.get_parts(geom), key=lambda g: g.area).simplify(.3)


def lotus_tower():
    m = Model()
    m.lathe(0, 0, [(41, 0), (41, 5)], "#dfe6e4", 40)
    m.lathe(0, 0, [(41, 5), (36, 13), (22, 15)], lambda band, i: "#9fc3cf" if i % 2 else "#c9dde2", 40)
    m.lathe(0, 0, [(17, 15), (11, 60), (8.5, 120), (8, 205)], "#a9bfa2", 24)
    m.lathe(0, 0, [(8, 205), (16, 214), (22, 226)], lambda band, i: "#6fa06a" if i // 2 % 2 else "#8dbb82", 32)
    m.lathe(0, 0, [(21, 224), (25, 238), (24, 252), (19, 266), (14, 275)], lambda band, i: "#a8468c" if i // 2 % 2 else "#cf6fb0", 32)
    m.lathe(0, 0, [(14, 275), (14, 280), (9, 285)], "#e7e2d8", 24)
    m.lathe(0, 0, [(3, 285), (2.2, 320), (.7, 356)], "#e7e2d8", 10)
    return m, GREEN, ("Lotus Tower in Colombo, a very tall slender tower: a round glass and white base, a smooth pale green stem, "
                      "a closed lotus bud of purple and pink petals with green sepals beneath, and a thin white antenna mast on top")


def town_hall():
    m = Model(-38.3)
    p = plan("r13887429", -38.3)
    m.block(p, 0, 16, WHITE, "#c9c2b4", belts=(13.2,))
    m.fenestrate(p, [(2, 5.5), (8, 11.5)], 4.6, 1.9, DARK, shortest=6)
    for a0, a1 in ((-44.5, -20), (17.5, 45)):                     # columns along both wings
        m.columns((a0, -29), (a1, -29), 7, .8, 13.2, .85, WHITE)
        m.prism((a0 - 2, -30.4, a1 + 2, -27), 13.2, 16, WHITE, "#ded7c8")
        m.prism((a0 - 2, -30.6, a1 + 2, -27), 0, .8, WHITE)
    m.steps((-18, -41, 15, -36), 0, 1.2, 4, "#ddd5c5", "b")
    m.prism((-18, -36, 15, -27), 0, 1.2, "#ddd5c5")
    m.columns((-16, -34.6), (13, -34.6), 6, 1.2, 13.6, 1, WHITE)
    m.prism((-18, -36, 15, -27), 13.6, 17.6, WHITE, "#ded7c8")
    m.prism((-10.5, -14, 7.5, 4), 14, 21, WHITE, "#ded7c8")
    m.lathe(-1.5, -5, [(7.2, 21), (7.2, 30)], WHITE, 32)
    for i in range(16):
        t = 2 * math.pi * i / 16
        m.column(-1.5 + 8.4 * math.cos(t), -5 + 8.4 * math.sin(t), 21, 30, .5, WHITE)
    m.lathe(-1.5, -5, [(9.3, 30), (9.3, 31.4)], WHITE, 32)
    m.dome(-1.5, -5, 8.2, 31.4, 10, WHITE, 32, tip=False)
    m.lathe(-1.5, -5, [(1.7, 41), (1.7, 45), (.3, 49)], WHITE, 12)
    return m, GREEN, ("Colombo Town Hall, a large white neoclassical building with a tall white dome on a ring of columns, a grand "
                      "entrance of six white columns, long wings lined with white columns and dark windows, creamy white painted walls, grey flat roofs")


def national_museum():
    m = Model(-10.5)
    p = plan("w138991604", -10.5)
    back = p.intersection(box(-60, -39.5, 60, 60))
    m.block(max(shapely.get_parts(back), key=lambda g: g.area), 0, 11, WHITE, "#cbbfae", belts=(9,))
    m.fenestrate(p.intersection(box(-60, -39.5, 60, 60)).simplify(1), [(1.5, 4), (6, 8.3)], 5, 1.8, DARK, shortest=8)
    m.hip((-38, 8, 39, 44), 11, 17, TILE, 0)
    m.hip((-38, -36, 37, -5), 11, 17, TILE, 0)
    m.block((-27.8, -55, 27.1, -38), 0, 13, WHITE, TILE, belts=(6.2, 11))
    m.hip((-25, -53, 25, -40), 11.8, 16, TILE, 0)
    for a0, a1 in ((-28.5, -19), (18.4, 27.8)):                   # end pavilions
        m.block((a0, -56.5, a1, -38), 0, 14.6, WHITE, "#d8cfbf", belts=(6.2, 12))
        m.openings((a0, -56.5), (a1, -56.5), 1.5, 5.4, 1, 2.4, DARK, True)
        m.openings((a0, -56.5), (a1, -56.5), 7.6, 11.4, 1, 2.4, DARK, True)
    m.openings((-28.5, -38), (-28.5, -56.5), 1.5, 5.4, 4, 2, DARK, True)
    m.openings((-28.5, -38), (-28.5, -56.5), 7.6, 11.4, 4, 2, DARK, True)
    for a0, a1 in ((-19, -5), (8, 18.4)):                         # arcades on two floors
        for z in (1.2, 7.4):
            m.openings((a0, -55), (a1, -55), z, z + 3.7, 4 if a0 < 0 else 3, 2.5, DARK, True)
    m.block((-5, -61, 8, -54), 0, 7, WHITE, "#d8cfbf", belts=(5.6,))   # entrance porch
    m.openings((-5, -61), (8, -61), 0, 5, 3, 3, DARK, True)
    m.openings((-5, -54), (-5, -61), 0, 5, 1, 4, DARK, True)
    m.openings((-5, -55), (8, -55), 7.8, 11, 3, 2.4, DARK, True)
    m.prism((-5, -55.8, 8, -53), 11.8, 14, WHITE)
    m.gable((-5, -55.8, 8, -53), 14, 17, WHITE, "b", .3)
    return m, GREEN, ("National Museum of Colombo, a grand white Italianate building from 1877 with two floors of round arched "
                      "openings, an arched entrance porch, a small central pediment, white balustrades, creamy white plaster walls and terracotta tiled roofs")


def nelum_pokuna_theatre():
    m = Model()
    p = plan("w232724407", 0)
    ring = lambda k: list(scale(p, k, k, origin=(0, 0)).exterior.coords)
    levels = [(1.5, .74, "#a84a35"), (6, .77, "#c0614a"), (8, .785, "#a84a35"), (13, .82, "#c0614a"), (15, .835, "#a84a35"),
              (20, .88, "#8fb3bd"), (26, .94, "#b7d3da"), (28, .96, "#8fb3bd"), (35, 1, "")]
    m.prism(scale(p, .92, .92, origin=(0, 0)), 0, 1.5, "#d9cdb8")
    for (z0, k0, colour), (z1, k1, _) in zip(levels, levels[1:]):
        lower, upper, group = ring(k0), ring(k1), m.group()
        for i in range(len(lower) - 1):
            m.face([(*lower[i], z0), (*lower[i + 1], z0), (*upper[i + 1], z1), (*upper[i], z1)], colour, group)
    for i in range(0, 72):                                        # steel ribs
        line = p.exterior.interpolate(i / 72, normalized=True)
        a, b, n = line.x, line.y, math.hypot(line.x, line.y)
        ta, tb = -b / n * .35, a / n * .35
        m.face([(a * .885 - ta, b * .885 - tb, 20), (a * .885 + ta, b * .885 + tb, 20), (a * 1.003 + ta, b * 1.003 + tb, 35), (a * 1.003 - ta, b * 1.003 - tb, 35)], "#e4eaea", lift=.4)
    m.prism(scale(p, .87, .87, origin=(0, 0)), 19, 24, "#a9b0b0", "#b9bfbd")
    m.prism(scale(p, .5, .5, origin=(0, 0)), 24, 30, "#c0614a", "#c9cdca")
    return m, GREEN, ("Nelum Pokuna Theatre in Colombo, a modern round theatre shaped like an open lotus flower with eight petal lobes: "
                      "terracotta red louvred lower walls, a flaring crown of pale blue glass panels with white steel ribs around the rim, and a grey flat roof inside")


def one_galle_face():
    parts = {i: FOOTPRINTS[i] for i in ("w839411964", "w839411971", "w839411972", "w705103818", "w839411973")}
    anchor = unary_union(list(parts.values())).centroid
    get = lambda i: plan(i, 0, anchor)
    m = Model()
    mall = get("w839411964")
    m.block(mall, 0, 30, "#d9cbb0", "#cfc8ba", rim=2)
    m.bands(mall, 5, 26, 7, 3.4, "#7f9aa6")
    m.prism(scale(mall, .55, .5), 28.8, 33, "#e7ddc9", "#b8c9a0")
    for i, top, wall, glass, crown in (("w839411971", 194, "#d8d2c4", "#55707f", 8), ("w839411972", 194, "#d8d2c4", "#55707f", 8),
                                       ("w705103818", 158, "#eee7d8", "#6f93a8", 5), ("w839411973", 134, "#c9d6da", "#5f8ea8", 5)):
        tower = get(i)
        m.block(tower, 0, top, wall, "#b9b4a8", rim=3)
        m.fenestrate(tower, [(z, z + 5.6) for z in range(33, int(top) - 9, 8)], 9, 7.2, glass)
        m.prism(scale(tower, .55, .55), top - 3, top + crown, wall)
    return m, GREEN, ("One Galle Face in Colombo, a modern development of four tall towers with neat grids of blue grey glass windows "
                      "and pale concrete frames, rising from a long low cream stone shopping mall with glass bands and a roof garden")


def old_parliament():
    p = plan("w340617005", .6)
    a, b, *_ = p.bounds
    m = Model(.6, (a, b))
    wood = "#5a4030"
    # Rear block, main block, then the entrance on the west. a runs east from the steps.
    m.block((37.5, 12.7, 58.5, 40.1), 0, 15.4, STONE, "#a85540", belts=(5, 12.6))
    m.hip((40, 15.5, 56, 37.5), 14.2, 19, TILE, 0)
    m.openings((40, 12.7), (57, 12.7), 5.8, 12, 5, 2, wood)
    m.columns((41.5, 11.9), (55.5, 11.9), 5, 5.6, 12.6, .7, STONE_TOP)
    m.openings((40, 12.7), (57, 12.7), 1.2, 3.6, 5, 1.6, DARK)
    m.block((16.6, 0, 38.2, 52.2), 0, 17, STONE, "#a85540", belts=(5, 13.2))
    m.gable((28, 2, 37, 50.2), 15.8, 19, TILE, "b", 0)
    m.gable((18, 2, 24, 50.2), 15.8, 18.4, TILE, "b", 0)
    m.prism((24, 2, 28, 50.2), 15.8, 16.8, "#929a9b")
    for b0, b1 in ((3.5, 16.4), (37, 48.7)):
        m.openings((16.6, b1), (16.6, b0), 5.8, 8.8, 4, 1.7, wood)
        m.openings((16.6, b1), (16.6, b0), 9.8, 12.6, 4, 1.7, wood)
        m.openings((16.6, b1), (16.6, b0), 1.2, 3.6, 4, 1.6, DARK)
        m.prism((14.6, b0 - .4, 16.6, b1 + .4), 0, 5.6, STONE)
        m.openings((14.6, b1), (14.6, b0), 1.2, 3.6, 4, 1.6, DARK)
        m.columns((15.5, b0 + .5), (15.5, b1 - .5), 5, 5.6, 13.2, .75, STONE_TOP)
        m.prism((14.4, b0 - .4, 16.6, b1 + .4), 13.2, 15.4, STONE)
    m.openings((19.5, 0), (35.5, 0), 5.8, 8.8, 4, 1.7, wood)
    m.openings((19.5, 0), (35.5, 0), 9.8, 12.6, 4, 1.7, wood)
    m.prism((19, -1.8, 36, 0), 0, 5.6, STONE)
    m.openings((19, -1.8), (36, -1.8), 1.2, 3.6, 5, 1.6, DARK)
    m.columns((20.4, -1), (34.6, -1), 5, 5.6, 13.2, .75, STONE_TOP)
    m.prism((19, -2, 36, 0), 13.2, 15.4, STONE)
    m.prism((16.6, 17.6, 23, 35.8), 15, 20.4, STONE, STONE_TOP)
    # Entrance: steps, six free-standing columns, pediment.
    m.prism((10.6, 17.6, 16.6, 35.8), 0, 5.2, STONE, STONE_TOP)
    m.openings((16.6, 34.8), (16.6, 18.6), 5.2, 9, 5, 1.8, "#7a4a2c")
    m.openings((16.6, 34.8), (16.6, 18.6), 10, 12.6, 5, 1.6, wood)
    m.columns((11.6, 18.7), (11.6, 34.7), 6, 5.2, 13.2, .85, STONE_TOP)
    m.prism((10.6, 17.6, 16.6, 35.8), 13.2, 15.4, STONE)
    m.gable((10.6, 17.6, 16.6, 35.8), 15.4, 19.8, STONE_TOP, "a", .4, STONE)
    m.steps((0, 19.4, 10.6, 34), 0, 5.2, 12, STONE_TOP, "a")
    for b0 in (17.6, 34):
        m.steps((0, b0, 10.6, b0 + 1.8), 0, 6, 3, STONE, "a")
    return m, GREEN, ("Old Parliament Building in Colombo, a grand neoclassical building of golden tan stone with rows of tall round Ionic "
                      "columns, a triangular pediment over six entrance columns, brown timber doors, wide pale stone steps, stone balustrades and weathered terracotta tiled roofs with one grey metal strip")


def secretariat():
    m = Model(1.3)
    p = plan("w196803023", 1.3)
    m.block(p, 0, 17, STONE, "#b9ab92", belts=(4.6, 14))
    m.fenestrate(p, [(1.2, 3.6), (5.8, 8.8), (10, 13)], 5, 1.9, "#5a4030", shortest=8)
    m.hip((-50, -5, 52, 10), 15.8, 20, TILE, 0)
    m.hip((-72, -27, -57, 27), 15.8, 20, TILE, 0)
    m.hip((65, -25, 77, 29), 15.8, 20, TILE, 0)
    m.columns((-71.5, -31), (-57.5, -31), 5, 5, 14, .8, STONE_TOP)
    m.prism((-73.5, -32, -55.5, -30), 0, 5, STONE)
    m.prism((-73.5, -32, -55.5, -30), 14, 16, STONE)
    return m, GREEN, ("a long government office building in Colombo from the 1920s, golden tan stone walls with rows of dark timber windows, "
                      "a short row of round columns on the end block, stone balustrades and long weathered terracotta tiled roofs")


def colombo_lighthouse():
    m = Model(17.5)
    m.steps((-12, -12, -9, 12), 0, 2.4, 4, "#d2c19c", "a")
    m.prism((-9, -9, 9, 9), 0, 2.4, "#cdbb95", "#ded0b0")
    m.prism((-6, -6, 6, 6), 2.4, 5, "#cdbb95", "#ded0b0")
    m.prism((-4, -4, 4, 4), 5, 6, "#cdbb95", "#ded0b0")
    for a, b in ((-7.5, -7.5), (7.5, -7.5), (-7.5, 7.5), (7.5, 7.5)):   # lions on the corners
        m.prism((a - 1, b - .7, a + 1, b + .7), 2.4, 3.8, "#b5a27c")
        m.dome(a - .7, b, .75, 3.8, 1.1, "#b5a27c", 12, tip=False)
    checks = lambda band, i: "#2f3336" if (band + i // 6) % 2 else "#f6f2e8"
    m.lathe(0, 0, [(3, 6), (2.8, 10.5), (2.6, 15), (2.45, 19.5), (2.3, 24)], checks, 24)
    m.lathe(0, 0, [(2.3, 24), (3.5, 25), (3.5, 26)], "#cdbb95", 24)
    m.lathe(0, 0, [(1.9, 26), (1.9, 28.4)], lambda band, i: "#f3d27a" if i % 3 else "#f6f2e8", 18)
    m.dome(0, 0, 2.1, 28.4, 1.7, "#f6f2e8", 18)
    return m, GREEN, ("Colombo Lighthouse, a round tower painted in large black and white checks, a tan stone gallery near the top, a glowing "
                      "glass lantern under a white cap, standing on a stepped square tan stone base with a stone lion on each corner")


def fort_railway_station():
    m = Model(-5.2)
    m.prism((-46, -13, 46, 6.3), 0, 1, "#cfc4ae")
    m.prism((-42.7, -6.2, 42.7, 6.3), 0, 9, WHITE)
    m.openings((-42.7, -6.2), (42.7, -6.2), 1, 4.6, 16, 3, DARK, True)
    m.openings((-42.7, 6.3), (-42.7, -6.2), 1, 4.6, 2, 3, DARK, True)
    m.openings((-42.7, 6.3), (-42.7, -6.2), 6, 8, 3, 1.5, DARK)
    m.gable((-42.7, -6.2, 42.7, 6.3), 9, 13, "#a9b0ae", "a", 1.2, WHITE)
    m.prism((-38, -1.6, 38, 1.7), 12, 14, WHITE)                  # raised vent along the ridge
    m.gable((-38, -1.6, 38, 1.7), 14, 15.2, "#a9b0ae", "a", .8, WHITE)
    for a in range(-42, 43, 7):
        m.column(a, -12, 1, 5.2, .3, "#7f3f33")
    m.face([(-45, -13, 5.2), (45, -13, 5.2), (45, -5.9, 6.6), (-45, -5.9, 6.6)], "#b9bfbc")
    m.prism((-45, -13.2, 45, -12.9), 4.6, 5.3, "#a04a38")
    m.prism((-8, 5.5, 8, 7), 0, 15, WHITE)                        # clock gable on the street side
    m.gable((-8, 5.5, 8, 7), 15, 19, WHITE, "b", .2)
    m.lathe(0, 6.2, [(.4, 19), (.2, 22)], WHITE, 6)
    return m, GREEN, ("Colombo Fort Railway Station, a long white colonial railway station with a grey corrugated metal gable roof and raised "
                      "ridge vent, a row of arched openings, and a long platform canopy of grey metal sheets on slim dark red iron columns")


def red_mosque():
    m = Model(13.8)
    red, white = "#b23a36", "#f4ece0"
    p = plan("r20279441", 13.8)
    p = Polygon(p.exterior)
    m.block(p, 0, 15, red, "#c98f78", rim=1.6)
    m.bands(p, .9, 14.6, 1.8, .9, white)
    pts = list(p.exterior.coords)
    m.fenestrate(p, [(1.5, 5.5), (8.2, 12)], 5, 2.3, DARK, True, 9)

    def minaret(a, b, r, top, dome):
        n = round(top / 1.5)
        rings = [(r, i * top / n) for i in range(n + 1)]
        m.lathe(a, b, rings, lambda band, i: white if band % 2 else red, 16)
        m.lathe(a, b, [(r * 1.35, top), (r * 1.35, top + r * .4)], white, 16)
        m.lathe(a, b, [(r * .9, top + r * .4), (r * .9, top + r * 1.3)], red, 16)
        m.dome(a, b, r * 1.05, top + r * 1.3, dome, lambda band, i: white if i % 2 else red, 16, .35)

    minaret(-23.5, 3, 4, 26, 8)
    minaret(-24.3, -9.5, 2.5, 22, 5.5)
    minaret(-24.3, 15, 2.5, 22, 5.5)
    minaret(-12, -11.8, 1.9, 19, 4)
    minaret(-14.5, 17.5, 1.9, 19, 4)
    minaret(-10, 3, 3.4, 20, 7)
    for a, b in ((-18, -13), (-6, -11), (1, -9.6), (8.2, -14), (10, -24.5), (18, -24), (25, -22)):
        minaret(a, b, .9, 16, 1.8)
    return m, GREEN, ("Red Mosque in Colombo, Jami Ul-Alfar, a famous mosque covered in bold red and white candy stripes of brick, with striped "
                      "round minarets topped by striped red and white onion domes, rows of pointed arched windows and a flat terracotta roof terrace")


def st_anthonys_shrine():
    m = Model(-11.7)
    roof = "#bf6a4e"
    m.prism((-9, -7.4, 21.6, 6.8), 0, 9, WHITE)
    m.openings((-8, -7.4), (21, -7.4), 2.2, 6.6, 6, 2, DARK, True)
    m.gable((-9, -7.4, 21.6, 6.8), 9, 14, roof, "a", .8, WHITE)
    m.prism((21.5, -4.4, 27, 2.4), 0, 7, WHITE)
    m.gable((21.5, -4.4, 27, 2.4), 7, 9.4, roof, "a", .5, WHITE)
    m.block((-20, -10.9, -8.5, 12), 0, 11, WHITE, "#d3cabb", belts=(6.6, 9.4))
    m.openings((-20, 5.2), (-20, -4.2), 0, 5.2, 3, 2.3, DARK, True)
    for b0 in (-10.9, 5.6):                                       # bell towers
        m.block((-20.4, b0, -14, b0 + 6.4), 0, 21, WHITE, "#d3cabb", belts=(6.6, 11, 14.6, 19))
        m.openings((-20.4, b0 + 6.4), (-20.4, b0), 15.6, 18.8, 1, 2.2, DARK, True)
        m.openings((-20.4, b0), (-14, b0), 15.6, 18.8, 1, 2.2, DARK, True)
        m.openings((-20.4, b0 + 6.4), (-20.4, b0), 1, 5, 1, 1.8, DARK, True)
        for a in (-19.9, -14.5):
            for b in (b0 + .5, b0 + 5.9):
                m.lathe(a, b, [(.45, 21), (.45, 22.2), (.05, 23)], WHITE, 8)
    m.prism((-20.6, -4.4, -17, 5.6), 0, 13.6, WHITE)
    m.openings((-20.6, 5.2), (-20.6, -4), 0, 5.2, 3, 2.3, DARK, True)
    m.openings((-20.6, 2.4), (-20.6, -1.2), 8, 12.8, 1, 2.6, "#7fa3ad", True)
    m.gable((-20.6, -4.4, -17, 5.6), 13.6, 17, WHITE, "a", .4)
    m.prism((-19, .4, -18.6, .8), 17, 20, WHITE)
    m.prism((-19, -.4, -18.6, 1.6), 18.4, 18.8, WHITE)
    return m, GREEN, ("St Anthony's Shrine in Colombo, a white church with two square bell towers with arched belfries, a central gable with a "
                      "cross and a blue arched niche, three arched doorways, creamy white plaster walls and a long terracotta tiled roof")


def seema_malaka():
    m = Model(37.9)
    p = plan("w98371172", 37.9)
    blue, timber, plinth = "#4a74a8", "#6b3f2a", "#efe9dc"
    m.prism(p, 0, 1.6, "#a58a6c", "#d9cfbd")

    def pavilion(rect, wall, ridge):
        a0, b0, a1, b1 = rect
        m.prism(rect, 1.6, 3, plinth)
        m.prism((a0 + .5, b0 + .5, a1 - .5, b1 - .5), 3, wall, timber)
        m.fenestrate((a0 + .5, b0 + .5, a1 - .5, b1 - .5), [(3.3, wall - .6)], 1.8, 1.1, "#3d2519", shortest=2)
        m.hip(rect, wall, ridge, blue, 1.6, trim="#f6f2e8")
        m.lathe((a0 + a1) / 2, (b0 + b1) / 2, [(.35, ridge - .2), (.1, ridge + 1.6)], "#d9a93f", 8)

    pavilion((-6.5, 1.5, 9.2, 16.5), 7.4, 14)
    pavilion((.2, 28.6, 6.2, 35.6), 6, 10.4)
    m.prism((-9, -22.5, 1, -12.5), 1.6, 3.2, plinth)              # terrace with the sacred tree
    m.lathe(-4, -17.5, [(.7, 3.2), (.5, 7)], "#7d5a3c", 8)
    for a, b, z, r in ((-4, -17.5, 6, 4.4), (-6.5, -16, 5.4, 3), (-1.8, -19.4, 5.4, 3)):
        m.dome(a, b, r, z, r, "#6c9a4f", 16, .1, False)
    for b in (-24, -20.5, -17, -13.5, -10):                       # row of golden Buddha statues
        m.prism((5.4, b - .8, 7, b + .8), 1.6, 2.8, plinth)
        m.lathe(6.2, b, [(.9, 2.8), (.7, 3.6), (.35, 4.4)], "#dca93c", 10)
        m.dome(6.2, b, .4, 4.4, .7, "#dca93c", 10)
    return m, GREEN, ("Seema Malaka temple in Colombo, Buddhist pavilions on flat stone platforms: dark carved timber walls, steep pyramid roofs of "
                      "glazed blue tiles with white trim and golden finials, a row of small golden Buddha statues, and a green bodhi tree on a white terrace")


def bmich():
    m = Model(8.1)
    p = plan("w198138267", 8.1).simplify(6)
    wall = scale(p, .84, .84, origin=(0, 0))
    m.prism(p, 0, 2, "#d8cfbd", "#e6dfcf")
    m.prism(wall, 2, 21, "#8fb0bd")
    m.fenestrate(wall, [(z, z + 3.4) for z in (3, 7.4, 11.8, 16.2)], 3.4, 2.7, "#5d8499")
    ring = list(orient_ccw(scale(p, .93, .93, origin=(0, 0))).coords)
    for q, r in zip(ring, ring[1:]):
        n = max(2, round(math.dist(q, r) / 5.2))
        for i in range(n):
            t = i / n
            a, b = q[0] + (r[0] - q[0]) * t, q[1] + (r[1] - q[1]) * t
            m.prism((a - .75, b - .75, a + .75, b + .75), 2, 21, WHITE)
    m.prism(scale(p, 1.03, 1.03, origin=(0, 0)), 21, 24, WHITE, "#e9e4d8")
    m.prism(scale(p, .55, .55, origin=(0, 0)), 24, 27, WHITE, "#dcd6c8")
    return m, GREEN, ("BMICH conference hall in Colombo, a large octagonal modernist hall from 1973: a wide flat white concrete roof slab carried by a "
                      "ring of tall slim white columns, blue glass walls behind them, on a pale stone terrace")


def orient_ccw(polygon):
    from shapely.geometry.polygon import orient
    return orient(polygon).exterior


def premadasa_stadium():
    m = Model()
    p = plan("w665919418", 0).buffer(20).buffer(-20)
    sides = 48
    edge = [p.exterior.interpolate(i / sides, normalized=True) for i in range(sides + 1)]
    ring = lambda k, z: [(q.x * k, q.y * k, z) for q in edge]

    def band(k0, z0, k1, z1, colour):
        lower, upper, groups = ring(k0, z0), ring(k1, z1), {}
        for i in range(sides):
            c = colour(i) if callable(colour) else colour
            if c not in groups:
                groups[c] = m.group()
            m.face([lower[i], lower[i + 1], upper[i + 1], upper[i]], c, groups[c])

    m.face(ring(.7, .1)[:-1], "#7fb35a")
    m.face([(q.x * .56, q.y * .56, .2) for q in edge[:-1]], "#93c46b", lift=.1)
    m.face([(-2, -12, .3), (2, -12, .3), (2, 12, .3), (-2, 12, .3)], "#d8c08a", lift=.2)
    band(.7, 0, .7, 2.5, "#e8e2d4")
    band(.7, 2.5, .82, 8, lambda i: "#d9a63a" if i // 4 % 2 else "#3f6aa0")
    band(.82, 8, .82, 11, "#e8e2d4")
    band(.82, 11, .97, 20, lambda i: "#3f6aa0" if i // 4 % 2 else "#d9a63a")
    band(1, 0, 1, 22, "#ddd3bf")
    band(.97, 20, 1, 22, "#ddd3bf")
    band(1.02, 24, .84, 27, "#eef0ee")                            # canopy
    band(1.02, 22, 1.02, 24, "#c9cecc")
    outer = Polygon([(q.x, q.y) for q in edge[:-1]])
    m.fenestrate(outer, [(2, 7), (10, 15)], 8, 5, "#6a6f70")
    for t in (45, 135, 225, 315):                                 # floodlights
        a, b = 116 * math.cos(math.radians(t)), 116 * math.sin(math.radians(t))
        m.lathe(a, b, [(1.6, 0), (.9, 52)], "#c3c7c6", 8)
        m.prism((a - 6, b - 1, a + 6, b + 1), 50, 60, "#f4f1e4")
    return m, MAGENTA, ("R. Premadasa cricket stadium in Colombo, a large round stadium with a bright green grass field and a tan cricket pitch in the "
                        "middle, stands with blocks of blue and yellow seats, a white curved canopy roof all around, grey concrete outer walls and four tall floodlight towers")


MODELS = [lotus_tower, town_hall, national_museum, nelum_pokuna_theatre, one_galle_face, old_parliament, secretariat, colombo_lighthouse,
          fort_railway_station, red_mosque, st_anthonys_shrine, seema_malaka, bmich, premadasa_stadium]

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    index = OUT / "guides.json"
    guides = json.loads(index.read_text()) if index.exists() else {}
    for build in MODELS:
        name = build.__name__.replace("_", "-")
        if sys.argv[1:] and name not in sys.argv[1:]:
            continue
        model, (colour, colour_name), subject = build()
        picture, size, per_unit, anchor = model.draw(colour)
        picture.save(OUT / f"{name}.png")
        guides[name] = {"scale": round(per_unit, 4), "anchor": anchor, "background": colour, "prompt":
            "Turn this drawing into a finished hand-painted illustration, keeping every line, shape, angle and position exactly where it is. "
            f"{subject}. Fine dark ink outlines, soft watercolour texture, light weathering, warm light from the left, "
            f"isolated on a flat solid {colour_name} background."}
        print(f"{name}: {size[0]} x {size[1]}, {per_unit:.1f} px per metre, {len(model.faces)} faces")
    index.write_text(json.dumps(guides, indent=2) + "\n")

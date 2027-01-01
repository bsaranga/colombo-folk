"""Landmarks of Colombo that stay as they are, simplified."""
import math

from shapely.geometry import Polygon

from model import PARTS, WHITE, Model, Side, landmark, linear, polygon, rect

SAND = {"walls": "#e0bf86", "trim": "#ead09c", "joinery": "#4b3b2a", "roof": "#ecd9c8"}


@landmark("old-parliament", osm="w340617005", faces=269)
def old_parliament(level, plot):
    """The Old Parliament: sandstone, with giant Ionic columns on a tall ground floor and broad steps towards the sea."""
    m = Model(level, colours=SAND, roof={"tiles": "flat"})
    m.plaster = "ashlar"
    top = m.temple(-26, 26, -9, 13, 4.6, 9.6, every=4.0)
    m.temple(-11, 11, 13, 28.5, 4.6, 9.6, every=4.0, open_sides=(1, 2, 3))
    for x0, x1 in ((-23.5, -10.5), (10.5, 23.5)):
        m.hip(rect(x0, x1, -6.5, 10.5), top, 17, over=.2)
    m.hip(rect(-8.5, 8.5, 15.5, 26), top, 17, over=.2)
    m.slab(rect(-9.8, 9.8, -7, 11), top - .2, top + 3.2, m.plaster)                         # the attic behind the pediment
    m.run("cornice", rect(-9.8, 9.8, -7, 11), top + 2.6, True)
    m.hip(rect(-8.8, 8.8, -6, 10), top + 3.2, 14, over=.1)
    front = Side((-26, -9), (26, -9))
    m.box(-11.5, 11.5, -15.5, -9, 0, 4.6, "stone", "stone", "bk")
    m.portico_on(front, 14.5, 37.5, 6.4, 4.6, top, 8, back=1, lintel=1.5)
    m.stairs(front, 17, 35, 6.5, 4.6, cheeks=2.2)
    m.put("urn", 0, -14.9, top + 3.55, 1.6)
    return m


@landmark("colombo-lighthouse", osm="w528048970", faces=240)
def lighthouse(level, plot):
    """The lighthouse on the sea front: a chequered tower on stepped terraces of stone."""
    m = Model(level, colours={"walls": "#f4f1e8", "trim": "#f1ecdf", "joinery": "#2c3438", "roof": "#ffffff"})
    for half, z0, z1 in ((9.5, 0, 1.7), (6.8, 1.7, 3.3), (4.6, 3.3, 4.8)):
        m.slab(rect(-half, half, -half, half), z0, z1, "stone", "stone")
        m.run("band", rect(-half, half, -half, half), z1 - .3, True)
    m.stairs(Side((-9.5, -9.5), (9.5, -9.5)), 5.5, 13.5, 0, 1.7, cheeks=1)
    m.stairs(Side((-6.8, -6.8), (6.8, -6.8)), 4.8, 8.8, 0, 3.3, low=1.7)
    for x, y in rect(-8.4, 8.4, -8.4, 8.4):
        m.box(x - .7, x + .7, y - .7, y + .7, 1.7, 2.9, "stone", "stone")
        m.put("urn", x, y, 2.9, 1.25)
    m.lathe("stone", 0, 0, [(3.5, 4.8), (3.5, 5.6), (3.15, 5.7)], WHITE * .9, 24 if m.near else 12)
    rows = 6
    m.checks(0, 0, [(3.1 - .9 * k / rows, 5.7 + 15.6 * k / rows) for k in range(rows + 1)], sectors=6)
    m.lathe("plaster", 0, 0, [(2.2, 21.3), (2.35, 21.7), (3.2, 22.5), (3.3, 22.9), (1.5, 22.92)], m.ink["trim"], 24 if m.near else 12)
    m.fence(polygon(3.15, 12), 22.9, colour="#33393c")
    m.lathe("glazing", 0, 0, [(1.55, 22.9), (1.55, 25.6)], linear("#ffe9b0"), 16 if m.near else 8, seams=5)
    m.lathe("lead", 0, 0, [(1.55, 25.6), (1.95, 25.7), (1.95, 25.95), (1.7, 26.0)], m.ink["trim"], 16 if m.near else 8)
    m.dome(0, 0, 25.95, 1.72, 1.6, "#f4f1e8", finial=.75)
    m.part("door-plain", Side((-1, -3.18), (1, -3.18)), 1, 5.65, .02, 1)
    return m


@landmark("fort-railway-station", osm="w232514810", faces=5)
def station(level, plot):
    """Fort Railway Station: brick and white stone under slate, with arcades, an iron and glass porch and a clock tower."""
    m = Model(level, walls={"finish": "brick"}, colours={"walls": "#f3ede0", "trim": "#f5efe2", "joinery": "#2f5a4a", "roof": "#dfe2e6"}, roof={"tiles": "slate", "overhang": .5, "vents": 0})
    for s in (-1, 1):
        m.wing(23, 11, s * 22, 1, height={"floors": 1, "ground": 5.6, "plinth": .4}, door="none", verandah={"kind": "arcade", "sides": ["front"], "depth": 3}, windows={"ground": "window-arch", "side": "window-arch"}, roof={"shape": "hip", "pitch": 34})
        m.wing(8.6, 13, s * 37.8, 0, height={"floors": 2, "ground": 5.6, "floor": 4.6, "plinth": .4}, door="none", windows={"ground": "window-arch", "best": "window-arch", "side": "window-sash"}, roof={"shape": "parapet"}, parapet={"kind": "balustrade", "urns": True, "panel": False})
        m.pyramid(s * 37.8, 0, 3.3, 10.7, 6.2, over=.3, deep=5.2)
    hall = m.wing(21, 13, 0, 0, height={"floors": 2, "ground": 6, "floor": 5.2, "plinth": .4}, door="door-arch", windows={"ground": "window-iron", "best": "window-venetian", "side": "window-arch"}, roof={"shape": "parapet"}, parapet={"kind": "balustrade", "urns": True, "panel": False}, bay=4.9)
    z = m.square_tower(0, 1.5, 2.9, [(hall.top, hall.top + 6.2, "window-arch", 2), (hall.top + 6.2, hall.top + 10.6, None, 0)], "brick", WHITE)
    m.clock_faces(0, 1.5, 2.9, z - 3.9, 1.45)
    for x, y in rect(-2.7, 2.7, -1.2, 4.2):
        m.box(x - .35, x + .35, y - .35, y + .35, z, z + 1.1)
        m.put("ball", x, y, z + 1.1, 1)
    m.pyramid(0, 1.5, 2.4, z, 7.5, over=.2, finial=1.1)
    m.awning(-9.5, 9.5, -11.5, -6.5, 4.4, 5.6, 7)
    return m


@landmark("red-mosque", osm="r20279441", faces=247)
def red_mosque(level, plot):
    """The Jami Ul-Alfar mosque: brick in red and white bands, cusped windows, and domes like pomegranates."""
    red, white = "#b03a2c", "#f4ece0"
    m = Model(level, colours={"walls": white, "trim": white, "joinery": white, "roof": "#c98f78"})
    for z0, z1 in ((0, 5.4), (5.4, 10.2), (10.2, 15)):
        m.walls(plot, z0, z1, "window-moorish", 3.1, 1.0, material="brick", bands=(.6, red, white))
        m.run("string", plot, z1 - .14, True)
    m.floor(Polygon(plot), 15, "plaster-worn", linear("#dcc7a4") * .8)
    for i, a in enumerate(plot):                                                            # a crown of little arches and turrets
        side = Side(a, plot[(i + 1) % len(plot)])
        m.block(side, 0, side.long, -.3, 0, 15, 15.9, "brick", linear(red), "b")
        count = max(1, round(side.long / 6))
        for k in range(1, count):
            m.minaret(*side.at(side.long * k / count, -.1, 0)[:2], .5, 14.5, 17.6, (red, white), .5)
        m.minaret(*a, 1.05, 0, 18.5, (red, white), .6)
    x0, y0 = min(plot, key=lambda p: p[1])
    front = max(((math.dist(a, b), a, b) for a, b in zip(plot, plot[1:] + plot[:1]) if b[0] - a[0] > 3 * abs(b[1] - a[1])), key=lambda e: e[0])
    side = Side(front[1], front[2])
    middle = side.long / 2
    for s, r, high in ((middle - 8.5, 1.9, 24), (middle + 8.5, 1.9, 24), (middle - 3.6, 1.5, 21), (middle + 3.6, 1.5, 21)):
        m.minaret(*side.at(s, .1, 0)[:2], r, 0, high, (red, white), .6, r * 1.45)
    cx, cy = side.at(middle, -6, 0)[:2]
    m.minaret(cx, cy, 3.4, 15, 24.5, (red, white), .6, 4.9)
    for s in (-1, 1):
        m.minaret(*side.at(middle + s * 9, -11, 0)[:2], 2.2, 15, 20, (red, white), .6, 3.2)
    return m


@landmark("national-museum", osm="w138991604", faces=10)
def museum(level, plot):
    """The National Museum: a white Italianate palace with two tiers of arches, urns along the roof and halls behind."""
    white = {"walls": "#f4f2ea", "trim": "#fbfaf5", "joinery": "#3c4a46", "roof": "#f0d8c8"}
    m = Model(level, colours=white, height={"floors": 2, "ground": 5.6, "floor": 5.2, "plinth": 1.3}, walls={"ground": "jointed", "corners": "pilasters"}, roof={"shape": "parapet", "tiles": "flat", "vents": 0},
              parapet={"kind": "balustrade", "urns": True, "panel": False}, windows={"ground": "window-arch", "best": "window-arch", "side": "window-arch"}, condition="excellent")
    arcade = {"kind": "arcade", "sides": ["front"], "depth": 3.2, "floors": 2, "column": "column-tuscan", "railing": "balustrade"}
    for s in (-1, 1):
        m.wing(20, 15, s * 20.5, -44, verandah=arcade, door="none", bay=3.6)
        m.wing(13, 21, s * 36.5, -45, height={"ground": 5.9, "floor": 5.6}, door="none", windows={"ground": "window-arch", "best": "window-venetian"})
    centre = m.wing(22, 21, 0, -45, height={"ground": 6.1, "floor": 5.8}, door="door-arch", windows={"ground": "window-arch", "best": "window-venetian"}, bay=4.6)
    front = Side((-11, -55.5), (11, -55.5))
    m.cross_roof(front, 4.5, 17.5, centre.top + .8, .1, 20, "pediment")
    m.box(-7.5, 7.5, -61.5, -55.5, 0, 1.3, "stone", "stone", "bk")
    porch = Side((-7.5, -61.5), (7.5, -61.5))
    m.arches(porch, [0, 5, 10, 15], 1.3, 6.9)
    for a, b in (((-7.5, -55.5), (-7.5, -61.5)), ((7.5, -61.5), (7.5, -55.5))):
        m.arches(Side(a, b), [0, 6], 1.3, 6.9)
    m.floor(Polygon(rect(-7.5, 7.5, -61.5, -55.5)), 6.9, "lead", WHITE * .6)
    m.run("cornice-plain", [(-7.5, -55.5), (-7.5, -61.5), (7.5, -61.5), (7.5, -55.5)], 6.55)
    for a, b in (((-7.5, -55.5), (-7.5, -61.5)), ((-7.5, -61.5), (7.5, -61.5)), ((7.5, -61.5), (7.5, -55.5))):
        m.railing("balustrade", Side(a, b), 0, math.dist(a, b), -.2, 6.9)
    m.stairs(porch, 3, 12, 0, 1.3, cheeks=1)
    m.wing(58, 84, 0, 9, courts=[[[13, 14], [45, 14], [45, 70], [13, 70]]], front=0, height={"floors": 2, "ground": 5, "floor": 4.6}, roof={"shape": "hip", "pitch": 24, "tiles": "flat", "vents": 2}, door="none", windows={"ground": "window-arch", "best": "window-sash", "side": "window-sash"})
    return m


@landmark("town-hall", osm="r13887429", faces=218)
def town_hall(level, plot):
    """Town Hall: a long white classical front with a great dome over the middle."""
    m = Model(level, colours={"walls": "#f6f3ea", "trim": "#fdfcf7", "joinery": "#3d4b52", "roof": "#e6c9b6"}, condition="excellent", roof={"tiles": "flat"})
    for s in (-1, 1):
        low = m.temple(*sorted((s * 20, s * 50)), -15, 17, 4.0, 8.6, every=4.4, column="column-tuscan", open_sides=(0, 2))
        m.hip(rect(*sorted((s * 20, s * 48.5)), -12.5, 14.5), low, 15, over=.2)
        m.wing(12, 44, s * 55, 0, height={"floors": 3, "ground": 4.9, "floor": 4.4, "plinth": .6}, roof={"shape": "parapet"}, parapet={"kind": "balustrade", "urns": True, "panel": False}, door="none", walls={"ground": "jointed", "corners": "quoins"},
               windows={"ground": "window-sash", "best": "window-venetian", "upper": "window-sash", "side": "window-sash"})
    top = m.temple(-20, 20, -18, 20, 4.0, 10.6, every=4.4, open_sides=(2,))
    front = Side((-20, -18), (20, -18))
    m.box(-15, 15, -24.5, -18, 0, 4.0, "stone", "stone", "bk")
    m.portico_on(front, 6, 34, 6.4, 4.0, top, 8, back=1)
    m.stairs(front, 8, 32, 6.5, 4.0, cheeks=2)
    m.square_tower(0, 1, 11, [(top - .2, top + 4.2, None, 0)], corners=False)
    m.great_dome(0, 1, top + 4.2, 8.6, 9.5, 16, colour="#f3f0e6", columns=True, lantern=2.0, finial=1.3)
    return m


@landmark("st-anthonys-shrine", osm="w497485473", faces=282)
def st_anthony(level, plot):
    """St Anthony's Shrine: a white church with two towers and a long tiled nave."""
    m = Model(level, colours={"walls": "#f7f4ea", "trim": "#ffffff", "joinery": "#4d6b8a", "roof": "#f2dccb"}, condition="excellent")
    m.walls(rect(-8, 8, -12, 24), 0, 9.5, "window-arch", 5.2, 2.2, only=(1, 3))
    m.run("cornice-plain", rect(-8, 8, -12, 24), 9.1, True)
    m.hip(rect(-8, 8, -12, 24), 9.5, 38, "roof-flat", over=.5, gables=(0,))
    m.wing(10, 6, 0, 26.5, turn=180, height={"floors": 1, "ground": 6.5}, door="none", roof={"shape": "hip", "pitch": 32}, windows={"ground": "window-arch", "side": "none"})
    m.walls(rect(-6, 6, -20, -12), 0, 9.5, "door-arch", 3.6, .1, only=(0,), material="plaster-jointed")
    m.walls(rect(-6, 6, -20, -12), 9.5, 15, "window-venetian", 9, 1.1, only=(0,))
    m.run("string", rect(-6, 6, -20, -12), 9.4, True)
    m.floor(Polygon(rect(-6, 6, -20, -12)), 15, "lead", WHITE * .6)
    m.cross_roof(Side((-6, -20), (6, -20)), 0, 12, 15, .1, 28, "pediment")
    for s in (-1, 1):
        z = m.square_tower(s * 9, -18.5, 3.1, [(0, 9.5, "window-arch", 1), (9.5, 16, "window-arch", 1), (16, 22, "window-arch", 1)])
        for x, y in rect(s * 9 - 2.8, s * 9 + 2.8, -21.3, -15.7):
            m.box(x - .35, x + .35, y - .35, y + .35, z, z + 1.1)
            m.put("ball", x, y, z + 1.1)
        m.belvedere(s * 9, -18.5, z, 1.9, 3.4, 8, "#6d93b8", finial=1.0)
    m.put("relief", 0, -20.15, 16.1, 1.3)
    m.stairs(Side((-12, -21.6), (12, -21.6)), 5, 19, 0, .6, run=.4)
    return m


@landmark("independence-memorial-hall", osm="w1078848223", faces=54)
def independence(level, plot):
    """Independence Memorial Hall, after the audience hall of Kandy: a great tiled roof on carved pillars, open on all sides."""
    m = Model(level, style="dutch", colours={"walls": "#e6d9bd", "trim": "#ece0c6", "joinery": "#6b4a2e", "roof": "#f0d5c4"})
    m.plaster = "ashlar"
    base = rect(-27.5, 27.5, -11, 11)
    m.slab(base, 0, 1.9, "stone", "stone")
    m.run("base", base, .1, True)
    m.run("band", base, 1.55, True)
    for s in (-1, 1):
        m.stairs(Side((-27.5 * s, 11 * -s), (27.5 * s, 11 * -s)), 23, 32, 0, 1.9, cheeks=1.2)
    floor = rect(-23.5, 23.5, -8, 8)
    m.slab(floor, 1.9, 2.4, "stone", "stone")
    for y in (-7.2, -2.6, 2.6, 7.2):
        m.row("column-square", (-22.6, y), (22.6, y), 15, 2.4, 6.2, 1.5)
    m.entablature(floor, 8.6, .9, False)
    m.floor(Polygon(floor), 8.7, "teak", WHITE * .7, up=False)
    m.hip(floor, 9.5, 38, "roof-round", over=2.1, limit=4.2)
    m.hip(rect(-19.4, 19.4, -3.9, 3.9), 12.9, 46, "roof-round", over=1.2)
    for i in range(4):
        a, b = floor[i], floor[(i + 1) % 4]
        side = Side(a, b)
        m.strip("valance", side, -2, side.long + 2, 2.05, 7.35)
    for s in (-1, 1):
        for x in (-6.5, 6.5):
            m.box(x - .8, x + .8, s * 11.4 - .8, s * 11.4 + .8, 0, 2.5, "stone", "stone")
            m.put("urn", x, s * 11.4, 2.5, 1.5)
    return m


@landmark("seema-malaka", osm="w98371172", faces=52)
def seema_malaka(level, plot):
    """Seema Malaka: timber halls on platforms in Beira Lake, joined by narrow bridges. The roof of the large one is blue."""
    m = Model(level, style="dutch", colours={"walls": "#e7dcc4", "trim": "#f0e8d6", "joinery": "#5a3c26", "roof": "#e8cdbb"})

    def hall(x, half, high, paint, tiles):
        m.slab(rect(x - half - 3, x + half + 3, -half - 3, half + 3), 0, 1.0, "stone", "stone")
        m.slab(rect(x - half, x + half, -half, half), 1.0, 1.5, "floor-tile", "stone")
        ring = rect(x - half + .4, x + half - .4, -half + .4, half - .4)
        for a, b in zip(ring, ring[1:] + ring[:1]):
            m.row("column-post", a, b, max(3, round(half * .9)), 1.5, high, 1.6)
            m.fence([a, b], 1.5, "railing-timber", closed=False)
        m.walls(rect(x - half * .6, x + half * .6, -half * .6, half * .6), 1.5, 1.5 + high, "window-louvre", 2.4, .2, material="teak", colour=WHITE)
        m.hip(rect(x - half, x + half, -half, half), 1.5 + high, 24, tiles, paint, over=1.6, limit=2.0)
        m.hip(rect(x - half * .62, x + half * .62, -half * .62, half * .62), 3.0 + high, 40, tiles, paint, over=.9)
        m.spike(x, 0, 2.3 + high + half * .62 * .84 + .8, 1.1)

    hall(0, 7.5, 3.8, "#4f7fb8", "roof-slate")
    hall(-25, 4, 3.0, "roof", "roof-round")
    m.slab(rect(15, 32, -10, 10), 0, 1.0, "stone", "stone")
    for x0, x1 in ((-18.5, -10.5), (10.5, 15)):
        m.slab(rect(x0, x1, -1.3, 1.3), .2, .9, "teak", WHITE)
        for y in (-1.3, 1.3):
            m.fence([(x0, y), (x1, y)], .9, "railing-timber", closed=False)
    m.lathe("plaster", 24, 0, [(3.6, 1), (3.6, 1.8), (2.9, 1.9), (2.9, 2.4)], m.ink["trim"], 24 if m.near else 12)      # a small dagoba
    m.dome(24, 0, 2.4, 2.7, 3.0, "#fbfaf4", finial=1.5)
    m.around("urn", 24, 0, 6.5, 1.0, 8, 1.0)
    return m


@landmark("galle-face-hotel", building="galle-face-hotel", faces=341)
def galle_face_hotel(level, plot):
    """The Galle Face Hotel: long cream wings under red tiles, with taller pavilions at the corners, facing the green and the sea."""
    m = Model(level, colours={"walls": "#f2e3bd", "trim": "#fbf6e8", "joinery": "#5b3a2a", "roof": "#f0d2c0"}, roof={"tiles": "flat", "overhang": .9, "pitch": 31, "vents": 0}, door="none",
              windows={"ground": "window-arch", "best": "window-sash", "upper": "window-sash", "side": "window-sash"}, height={"floors": 4, "ground": 5, "floor": 3.9, "plinth": .6}, walls={"ground": "jointed", "corners": "none"}, condition="excellent")
    arcade = {"kind": "arcade", "sides": ["front"], "depth": 3.4, "floors": 1, "above": "rooms"}
    for s in (-1, 1):
        m.wing(37, 15, s * 27, -16, verandah=arcade, roof={"shape": "hip"})
        m.wing(44, 13, s * 49, 8, turn=s * 90, roof={"shape": "hip"})
        for y in (-17, 20):
            tall = m.wing(14, 14, s * 49.5, y, height={"floors": 5}, windows={"best": "window-venetian"}, roof={"shape": "hip", "pitch": 35})
            m.spike(s * 49.5, y, tall.ridge - .1, 1)
    centre = m.wing(18, 19, 0, -17, height={"floors": 5}, door="door-arch", windows={"best": "window-venetian"}, roof={"shape": "hip", "pitch": 35}, portico={"columns": 4, "column": "column-tuscan", "floors": 1, "depth": 4.5})
    m.spike(0, -15, centre.ridge - .1, 1.2)
    m.wing(20, 24, 0, 6, roof={"shape": "hip"}, height={"floors": 4})
    for s in (-1, 1):
        for x in (18, 26, 34):
            m.put("urn", s * x, -25.2, 0, 1.6)
    return m

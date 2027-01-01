"""What stands in this Colombo where the real one has modern buildings."""
import math

from shapely.geometry import Polygon

from model import PARTS, WHITE, Model, Side, landmark, linear, polygon, rect


@landmark("beira-clock-tower", osm="w728831229", faces=205)
def clock_tower(level, plot):
    """The Beira Clock Tower: brick and white stone in bands, a belfry, and a steep copper roof over the lake."""
    m = Model(level, walls={"finish": "brick"}, colours={"walls": "#f3ead8", "trim": "#f4ecdc", "joinery": "#2f4a44", "roof": "#7fa393"})
    copper = linear("#7fb09c")
    for half, z0, z1 in ((17, 0, .6), (13.5, .6, 1.2), (10, 1.2, 1.8)):
        m.slab(polygon(half, 8, start=math.pi / 8 * 0), z0, z1, "stone", "stone")
    bands = (1.5, WHITE, linear("#f0dfc8") * 1.1)
    base = rect(-5.4, 5.4, -5.4, 5.4)
    for a, b in zip(base, base[1:] + base[:1]):
        m.arches(Side(a, b), [0, 3.6, 7.2, 10.8], 1.8, 7.8)
    m.floor(Polygon(base), 7.6, "plaster", m.ink["trim"] * .6, up=False)
    m.entablature(base, 7.8, 1.3, True, colour="trim")
    z = m.square_tower(0, 0, 3.9, [(1.8, 15.5, None, 0), (15.5, 24, "window-arch", 2), (24, 32.5, "window-arch", 2)], "brick", WHITE)
    m.square_tower(0, 0, 4.3, [(32.5, 40, None, 0)], "brick", WHITE)
    m.clock_faces(0, 0, 4.3, 33.1, 2.75)
    for x, y in rect(-3.9, 3.9, -3.9, 3.9):                                                  # buttresses that end in little spires
        m.box(x - .8, x + .8, y - .8, y + .8, 1.8, 38.5, "brick", WHITE)
        m.pyramid(x, y, .8, 38.5, 4.4, "lead", copper, .15, .5)
    belfry = rect(-3.6, 3.6, -3.6, 3.6)
    for a, b in zip(belfry, belfry[1:] + belfry[:1]):
        m.arches(Side(a, b), [0, 2.4, 4.8, 7.2], 40, 45.2)
    m.run("cornice", belfry, 44.7, True)
    m.slab(rect(-4.4, 4.4, -4.4, 4.4), 39.9, 40.3)
    m.fence(rect(-4.3, 4.3, -4.3, 4.3), 40.3, "balustrade", "trim")
    m.pyramid(0, 0, 3.6, 45.2, 11.5, "lead", copper, .6, 1.8)
    m.around("dormer", 0, 0, 3.55, 45.5, 4, .95, start=-math.pi / 2)
    for k in range(8):
        a = math.tau * (k + .5) / 8
        m.put("column-iron", 14.6 * math.cos(a), 14.6 * math.sin(a), .6, .9)
    return m


GRAND = dict(type="grand", tower="none", roof={"shape": "mansard", "tiles": "slate"}, verandah={"kind": "arcade", "sides": ["front"], "depth": 3.4, "floors": 1}, parapet={"kind": "balustrade", "urns": True, "panel": False})


@landmark("galle-face-arcade", osm="w839411964", faces=256)
def arcade(level, plot):
    """The Galle Face Arcade and Grand Hotel: four blocks of shops and hotel rooms joined by streets under glass, with a great dome of iron and glass where they cross."""
    m = Model(level, colours={"walls": "#efdcb8", "trim": "#fbf5e6", "joinery": "#2f5a4a", "roof": "#dde1e6"}, walls={"finish": "limewash", "ground": "jointed", "corners": "pilasters"}, condition="excellent")
    hall, cross = 9, 9                                                                       # half the width of the two glass streets
    look = dict(GRAND, height={"floors": 4, "ground": 6, "floor": 4.4, "plinth": .3}, windows={"ground": "window-arch", "best": "window-venetian", "upper": "window-sash", "side": "window-arch"})
    wide, deep = 118, 46
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.wing(wide, deep, sx * (cross + wide / 2), sy * (hall + deep / 2), turn=0 if sy < 0 else 180, **look, turrets="none", bay=5.2,
                   courts=[[[15, 14], [50, 14], [50, 32], [15, 32]], [[68, 14], [103, 14], [103, 32], [68, 32]]])
    top = 6 + 3 * 4.4 + .3
    for s in (-1, 1):                                                                        # the long street, and the short one
        m.vault(*sorted((s * 15, s * (cross + wide))), -hall, hall, top - 4, 9, along="x", ends="1" if s > 0 else "0")
        m.vault(-cross, cross, *sorted((s * 15, s * (hall + deep - 3))), top - 4, 9, along="y")
    m.floor(Polygon(rect(-127, 127, -hall, hall)), .32, "floor-checker", WHITE)
    m.floor(Polygon(rect(-cross, cross, -hall - deep, hall + deep)), .34, "floor-checker", WHITE)
    drum = polygon(17, 8)
    m.walls(drum, top - 1.5, top + 5.5, "fan", 8, .9, scale=1.25, colour="trim")
    m.run("cornice", drum, top + 4.9, True)
    sides = 24 if m.near else 16
    m.lathe("glazing", 0, 0, [(17.2 * math.cos(math.pi / 2 * k / 7), top + 5.5 + 14.5 * math.sin(math.pi / 2 * k / 7)) for k in range(7)] + [(2.2, top + 20)], WHITE, sides, seams=26)
    for k in range(8):
        a = math.tau * (k + .5) / 8
        m.box(17 * math.cos(a) - 1, 17 * math.cos(a) + 1, 17 * math.sin(a) - 1, 17 * math.sin(a) + 1, top - 1.5, top + 7)
        m.put("urn", 17 * math.cos(a), 17 * math.sin(a), top + 7, 2)
    m.belvedere(0, 0, top + 19.6, 2.4, 5, 8, "#7fb09c", finial=1.8)
    front = -hall - deep
    for s in (-1, 1):                                                                        # the gate towards the green, between two towers
        z = m.square_tower(s * 13.5, front + 3, 5, [(0, 6.3, "window-arch", 1), (6.3, 15, "window-venetian", 1), (15, 23.5, "window-arch", 2), (23.5, 30, None, 0)])
        m.clock_faces(s * 13.5, front + 3, 5, z - 5.6, 2.2)
        for x, y in rect(s * 13.5 - 4.5, s * 13.5 + 4.5, front - 1.5, front + 7.5):
            m.box(x - .6, x + .6, y - .6, y + .6, z, z + 1.6)
            m.put("urn", x, y, z + 1.6, 1.5)
        m.great_dome(s * 13.5, front + 3, z, 4.3, 4.2, 8, colour="#7fb09c", lantern=1.0, finial=1.2)
        m.turret(s * (cross + wide - 1.2), front + 1.2, 4.2, [0, 6.3, 10.7, 15.1, 19.5, 24], None, "dome", window="window-arch")
        m.turret(s * (cross + wide - 1.2), -front - 1.2, 4.2, [0, 6.3, 10.7, 15.1, 19.5, 24], None, "dome", window="window-arch")
    gate = Side((-8.6, front - 1), (8.6, front - 1))
    m.slab(rect(-8.6, 8.6, front + .2, front + 4), 15.5, 21.5)
    face = Polygon([(0, 0), (1.6, 0), *[(8.6 - 7 * math.cos(math.pi * k / 20), 8.4 + 7 * math.sin(math.pi * k / 20)) for k in range(21)], (15.6, 0), (17.2, 0), (17.2, 21.5), (0, 21.5)])
    m.mesh.area(m.plaster, face, lambda p: gate.at(p[0], .8, p[1]), lambda p: (p[0] / 2, p[1] / 2), m.ink["trim"], normal=(0, -1, 0))
    m.part("fan", gate, 8.6, 8.4, -1.2, 2.3)
    m.run("cornice", [(-8.6, front - 1.8), (8.6, front - 1.8)], 20.9)
    m.cross_roof(gate, 0, 17.2, 21.5, .8, 22, "pediment")
    m.awning(-38, -20, front - 5, front, 4.6, 5.6, 6)
    m.awning(20, 38, front - 5, front, 4.6, 5.6, 6)
    return m


@landmark("royal-opera-house", osm="w232724407", faces=252)
def opera(level, plot):
    """The Royal Opera House: a loggia over an arcade, domed pavilions at the corners and a green dome over the auditorium."""
    m = Model(level, colours={"walls": "#efdfbd", "trim": "#fbf5e6", "joinery": "#6b2f2a", "roof": "#dfe2e6"}, walls={"finish": "limewash", "ground": "jointed", "corners": "pilasters"}, condition="excellent", roof={"tiles": "slate", "vents": 0})
    base = rect(-30, 30, -31, -14)
    m.box(-34, 34, -42, 46, 0, .9, "stone", "stone")
    for a, b in ((base[0], base[1]), (base[1], base[2]), (base[3], base[0])):
        long = math.dist(a, b)
        n = round(long / 5)
        m.arches(Side(a, b), [long * k / n for k in range(n + 1)], .9, 8.5)
    m.floor(Polygon(base), 8.5, "floor-checker", WHITE)
    front = Side(base[0], base[1])
    for k in range(13):                                                                      # pairs of columns on the loggia
        for d in (-.75, .75):
            m.part("column-ionic", front, 60 * k / 12 * .96 + 1.2 + d * .8, 8.5, -1, 1.35, 9.6)
    m.railing("balustrade", front, 0, 60, -.3, 8.5)
    inner = rect(-28, 28, -27, 10)
    m.walls(inner, 8.5, 18.1, "window-venetian", 4.6, 1.2, only=(0,), scale=1.45)
    m.walls(inner, 0, 8.5)
    m.entablature(base, 18.1, 2.4, True)
    for s in (-1, 1):
        x = s * 29
        z = m.square_tower(x, -27, 5.6, [(0, 8.5, "window-arch", 1), (8.5, 18.1, "window-venetian", 1), (18.1, 24, "window-arch", 2)])
        m.great_dome(x, -27, z, 4.8, 3.2, 8, colour="#7fb09c", lantern=1.1, finial=1.2)
        m.wing(30, 12, s * 31, 2, turn=s * 90, type="grand", turrets="none", tower="none", verandah={"kind": "none"}, height={"floors": 3, "ground": 6.9, "floor": 5, "plinth": .9}, windows={"ground": "window-arch", "best": "window-venetian", "upper": "window-sash", "side": "window-sash"}, door="none")
    m.cross_roof(front, 21, 39, 20.5, .2, 20, "pediment")
    m.great_dome(0, -4, 18.1, 17.5, 7.5, 20, 13, colour="#7fb09c", ribs=20, lantern=2.6, finial=1.8, columns=True)
    m.slab(rect(-19, 19, 12, 42), 0, 27, m.plaster, "walls")                                 # the stage tower
    for z0 in (.9, 10):
        m.walls(rect(-19.05, 19.05, 11.95, 42.05), z0, z0 + 8.5, "window-arch", 5, 1.6)
    m.run("string", rect(-19, 19, 12, 42), 18.4, True)
    m.run("cornice", rect(-19, 19, 12, 42), 26.4, True)
    m.hip(rect(-19, 19, 12, 42), 27, 30, "roof-slate", over=.5)
    for s in (-1, 1):
        m.put("urn", s * 19, 12.5, 27, 2)
    m.stairs(Side((-34, -42), (34, -42)), 8, 60, 0, .9, run=.45)
    for s in (-1, 1):
        for x in (12, 22):
            m.box(s * x - .9, s * x + .9, -38.9, -37.1, .9, 2.6, "stone", "stone")
            m.put("lamp", s * x, -38, 2.6, 2.2)
    return m


@landmark("exhibition-palace", osm="w198138267", faces=82)
def exhibition(level, plot):
    """The Exhibition Palace: a cross of iron and glass halls on a low brick base, after the exhibitions of the 1880s."""
    m = Model(level, walls={"finish": "brick"}, colours={"walls": "#f3ead8", "trim": "#f6f1e4", "joinery": "#2f5a4a", "roof": "#dfe2e6"}, condition="excellent")
    m.slab(polygon(53, 8), 0, .8, "stone", "stone")
    for along, (x0, x1, y0, y1) in (("x", (-48, 48, -11, 11)), ("y", (-11, 11, -48, 48))):
        m.walls(rect(x0, x1, y0, y1), .8, 7.6, "window-iron", 4, 1.2, colour=WHITE)
        m.run("cornice-plain", rect(x0, x1, y0, y1), 7.2, True)
        if along == "x":
            m.walls(rect(x0, x1, y0, y1), 7.6, 12.5, "window-iron", 3.4, .5, material="lead", colour="trim", only=(0, 2))
            for a, b in ((x0, -14), (14, x1)):
                m.vault(a, b, y0, y1, 12.5, 11, along, ends="0" if a == x0 else "1")
        else:
            m.walls(rect(x0, x1, y0, y1), 7.6, 12.5, "window-iron", 3.4, .5, material="lead", colour="trim", only=(1, 3))
            for a, b in ((y0, -14), (14, y1)):
                m.vault(x0, x1, a, b, 12.5, 11, along, ends="0" if a == y0 else "1")
    drum = polygon(16.5, 8)
    m.walls(drum, .8, 21, colour="trim", material="lead")
    m.walls(drum, 21, 28, "fan", 8, .8, scale=1.2, material="lead", colour="trim")
    m.run("cornice", drum, 27.4, True)
    sides = 24 if m.near else 16
    m.lathe("glazing", 0, 0, [(16.3 * math.cos(math.pi / 2 * k / 7), 28 + 15 * math.sin(math.pi / 2 * k / 7)) for k in range(7)] + [(2, 43)], WHITE, sides, seams=26)
    m.belvedere(0, 0, 42.6, 2.2, 4.6, 8, "#7fb09c", finial=1.8)
    for k in range(4):                                                                       # a tower in each corner of the cross
        a = math.tau * (k + .5) / 4
        x, y = 27 * math.cos(a), 27 * math.sin(a)
        z = m.square_tower(x, y, 3.6, [(.8, 7.6, "window-arch", 1), (7.6, 14.5, "window-arch", 1), (14.5, 21, "window-arch", 2)], "brick", WHITE)
        m.pyramid(x, y, 3.2, z, 9, "roof-slate", "roof", .5, 1.2)
        m.hip(rect(*sorted((math.copysign(11, x), math.copysign(24, x))), *sorted((math.copysign(11, y), math.copysign(24, y)))), 6.2, 18, "glazing", WHITE, over=.3)
        m.walls(rect(*sorted((math.copysign(11, x), math.copysign(24, x))), *sorted((math.copysign(11, y), math.copysign(24, y)))), .8, 6.2, "window-iron", 4, .7, scale=1, colour=WHITE)
    m.awning(-8, 8, -54, -48, 5, 6, 5)
    return m


@landmark("cricket-ground", osm="w665919418", faces=183)
def cricket(level, plot):
    """The cricket ground: a pavilion with verandahs and two turrets, and open stands on iron columns round an oval."""
    m = Model(level, colours={"walls": "#f4ecd8", "trim": "#fbf7ec", "joinery": "#2f5a4a", "roof": "#e8cdbb"}, condition="excellent", roof={"tiles": "flat"})
    m.disc(0, 0, 88, .12, "plaster-worn", "#8fa35c", 48)
    m.floor(Polygon(rect(-1.6, 1.6, -10, 10)), .2, "plaster-worn", linear("#d9c79a"))
    sides, inner, outer = 28, 86, 103
    for k in range(sides):
        a, b = (math.tau * (k + e) / sides + math.pi / 2 for e in (0, 1))
        if abs((math.degrees((a + b) / 2) - 90 + 180) % 360 - 180) < 27:                      # the pavilion stands here
            continue
        spot = lambda r, t: (r * math.cos(t), r * math.sin(t))
        side = Side(spot(outer, a), spot(outer, b))
        m.walls([spot(outer, a), spot(outer, b)], 0, 7.5, "window-arch" if k % 2 else None, 6, 1.5, material="brick", colour=WHITE, closed=False)
        m.run("cornice-plain", [spot(outer, a), spot(outer, b)], 7.1)
        rows = 8 if m.near else 3
        for i in range(rows):                                                                # the benches
            r0, r1, z = inner + (outer - inner) * i / rows, inner + (outer - inner) * (i + 1) / rows, .8 + 6.0 * (i + 1) / rows
            low = .8 + 6.0 * i / rows if i else 0
            p = [spot(r0, b), spot(r0, a), spot(r1, a), spot(r1, b)]
            m.mesh.quad("plaster", [(*p[0], low), (*p[1], low), (*p[1], z), (*p[0], z)], [(0, 0), (5, 0), (5, .4), (0, .4)], m.ink["trim"] * .7)
            m.mesh.quad("teak", [(*p[0], z), (*p[1], z), (*p[2], z), (*p[3], z)], [(0, 0), (9, 0), (9, 2), (0, 2)], WHITE)
        high = 11.5
        p = [spot(inner + 3, b), spot(inner + 3, a), spot(outer + 1, a), spot(outer + 1, b)]
        m.mesh.quad("roof-iron", [(*p[0], high + 1.4), (*p[1], high + 1.4), (*p[2], high), (*p[3], high)], [(0, 0), (7, 0), (7, 5), (0, 5)], linear("#b9c4b4"))
        m.mesh.quad("lead", [(*p[i], h) for i, h in ((3, high - .05), (2, high - .05), (1, high + 1.35), (0, high + 1.35))], [(0, 0), (9, 0), (9, 6), (0, 6)], m.ink["trim"] * .6)
        m.strip("valance", Side(p[0], p[1]), 0, math.dist(p[0], p[1]), 0, high + .75)
        m.put("column-iron", *spot(inner + 3.3, a), 1.4, 1.4, high - .1, math.degrees(a) + 90)
        m.put("column-iron", *spot(outer - .8, a), 6.8, 1, high - 6.7, math.degrees(a) + 90)
    y = 94
    gallery = {"kind": "columns", "sides": ["front", "side"], "depth": 3.6, "floors": 2, "column": "column-post", "railing": "railing-timber", "valance": True}
    house = m.wing(62, 24, 0, y, turn=0, type="bungalow", height={"floors": 2, "ground": 4.8, "floor": 4.4, "plinth": 1.4}, verandah=gallery, roof={"shape": "hip", "pitch": 30, "vents": 2}, door="door-arch", portico={"columns": 0})
    m.cross_roof(Side((-31, y - 12), (31, y - 12)), 22, 40, house.top, .2, 32, "pediment")
    for s in (-1, 1):
        z = m.square_tower(s * 31, y - 6, 3.6, [(0, 6.2, "window-arch", 1), (6.2, 10.6, "window-arch", 1), (10.6, 15, "window-arch", 2)])
        m.pyramid(s * 31, y - 6, 3.2, z, 6.5, "roof-flat", "roof", .9, 1.1)
    z = m.square_tower(0, y + 1, 2.6, [(house.ridge - 2, house.ridge + 4.6, None, 0)])
    m.clock_faces(0, y + 1, 2.6, z - 3.9, 1.35)
    m.belvedere(0, y + 1, z, 1.9, 3.4, 8, "#7fb09c", finial=1.1)
    return m


@landmark("colombo-emporium", building="colombo-city-center", faces=126)
def emporium(level, plot):
    """The Colombo Emporium: a department store of six floors with show windows, a mansard roof and domes on its corners."""
    m = Model(level, walls={"finish": "brick", "corners": "pilasters"}, colours={"walls": "#f0e3cc", "trim": "#f8f1e0", "joinery": "#6b2f2a", "roof": "#dde1e6"}, condition="excellent")
    shape = Polygon(plot).buffer(-4, join_style="mitre")
    ring = [tuple(p) for p in shape.exterior.coords[:-1]]
    ring = ring if Polygon(ring).exterior.is_ccw else ring[::-1]
    levels = [0, 6.5, 11.3, 15.8, 20.3, 24.5]
    for i, (z0, z1) in enumerate(zip(levels, levels[1:])):
        window = ("window-iron", "window-venetian", "window-arch", "window-arch", "window-sash")[i]
        m.walls(ring, z0, z1, window, (4.2, 4.6, 4.6, 4.6, 3.2)[i], (.9, .7, .9, .9, .9)[i], scale=1.25 if i == 0 else None, material="plaster-jointed" if i == 0 else None, colour="trim" if i == 0 else None)
        m.run("cornice-plain" if i == 0 else "string", ring, z1 - (.36 if i == 0 else .12), True)
    top = levels[-1]
    m.run("cornice", ring, top - .6, True)
    m.hip(ring, top, 70, "roof-slate", over=.1, limit=4.2)
    for i, a in enumerate(ring):
        side = Side(a, ring[(i + 1) % len(ring)])
        count = max(1, round(side.long / 5))
        for k in range(1, count):
            m.part("dormer", side, side.long * k / count, top + .2, -.15, 1.05)
        for s in (0, side.long) if m.near else ():
            m.block(side, max(0, s - 1), min(side.long, s + 1), 0, .25, 0, top, "plaster", m.ink["trim"], "kb")
        d1 = side.d
        inwards = (-(side.n[0] + Side(ring[i - 1], a).n[0]), -(side.n[1] + Side(ring[i - 1], a).n[1]))
        size = math.hypot(*inwards)
        x, y = a[0] + inwards[0] / size * 3.2, a[1] + inwards[1] / size * 3.2
        m.turret(x, y, 4.6, [*levels, top + 5.5], None, "dome", math.atan2(d1[1], d1[0]), window="window-arch")
    c = Polygon(ring).centroid
    m.square_tower(c.x, c.y, 11, [(top + 3, top + 8, None, 0)], corners=False)
    m.great_dome(c.x, c.y, top + 8, 9.5, 6, 16, 10.5, colour="#7fb09c", lantern=2.2, finial=1.6, columns=True)
    return m

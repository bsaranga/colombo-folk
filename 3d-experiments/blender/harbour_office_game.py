"""The Harbour Office for the game: simple shapes for three distances, with the detailed model baked onto them.

    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 --python harbour_office_game.py
    ... -- mid                  only that one; any of near, mid and far
    ... -- near shapes x.blend  only the shapes, to look at

in:   harbour-office.blend, flag.npz
out:  ../viewer/models/harbour-office-{near,mid,far}.glb, and its entry in index.json there

Needs basisu (brew install basis_universal). The closest the camera of the city gets is 500 m from what it looks at, and about 190 m from
a building at the edge of the screen. One metre is then 6 and 16 pixels, so whatever is smaller than a hand is only painted on."""
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import harbour_office as h  # noqa: E402
import light  # noqa: E402
from harbour_office import (BACK, BALCONY, BEHIND, CORNER, CORNICE, DEEP, ENDS, FACE, FLOOR, FRONT, HALF, LEFT, P, PARAPET, PORCH, REAR, RIGHT, SIDES,  # noqa: E402
                            SPRING, SPRING2, STRING, T, TOP, TOWER, UPPER, X)
from light import lining, moulding, pierced, plate, pointed  # noqa: E402
from shaping import Frame, Part, lathe, tube  # noqa: E402

OUT = HERE.parent / "viewer" / "models"
# For each distance: from how many metres, pixels along the side of its pictures, how many shapes the flag's movement is mixed from, and its squares
LEVELS = {"near": (0, 1024, 16, (12, 4)), "mid": (700, 512, 8, (8, 2)), "far": (1400, 256, 5, (4, 1))}
SHADE = {"near": .35, "mid": .4, "far": .85}                   # how much of the shade goes into the colours: most where it is all there is
ABOUT = "Port District: the office of the harbour master"

INNER = 10.9                                                  # the rooms: half their width
EDGE = [(T, 0), (X, 0), (X, DEEP), (3, DEEP), (3, DEEP + .5), (-3, DEEP + .5), (-3, DEEP), (-X, DEEP), (-X, 0), (-T, 0)]     # round the building, from one side of the tower to the other
MIDDLE = Frame(3, DEEP + .5, 180)                             # the middle of the back
POSTS = [(FACE, s * (X - CORNER - h.BAY * i)) for s in (-1, 1) for i in (1, 2, 3)] + [(BEHIND, CORNER + REAR * i) for i in (1, 2, 3, 7, 8, 9)] + [(BEHIND, 11), (BEHIND, 17)]

# What is baked onto each kind of shape: which objects, how far outside the shape to start looking, and how far to look
BUILDING = ["Walls", "Arches and mouldings", "Rooms", "Shut windows", "Balustrades", "Gables", "Tower", "Tower mouldings", "Porch", "Porch mouldings"]
THINGS = ["Tub", "Anchor", "Bollard", "Rope", "Mooring stone", *(f"Crate {i}" for i in range(1, 6))]
BAKES = {
    "walls": (BUILDING, .2, 1.0), "flat": ([*BUILDING, "Behind the arches"], .3, 3.7),
    "flat back": ([*BUILDING, "Behind the corners"], .7, 4.1), "mouldings": (BUILDING, .15, .7), "rooms": (["Rooms", "Shut windows"], .1, .5),
    "rails": (["Balustrades", "Porch mouldings", "Behind the rails"], .08, .6), "wings": (["Doors and windows"], .04, .12),
    "roof": (["Tiles", "Under the tiles", "Dome"], .3, .8), "quay": (["Paving", "Quay edge", "Rope", "Anchor rope"], .25, .6), "quay front": (["Quay edge", "Rope"], .42, .8),
    "things": (THINGS, .12, .45), "palm": (["Palm"], .35, .8), "rope": (["Anchor rope"], .06, .25), "pole": (["Dome"], .1, .3), "coil": (["Anchor rope"], .2, .7), "flag": (["Flat flag"], .1, .3),
}

ROUND = {"rope", "pole"}                                      # so thin that they have three or four sides, but are lit as if they were round


class Shapes(dict):
    """Parts by what is baked onto them, and how sharp: 1 is as sharp as the front."""
    def __call__(self, kind, sharp=1.0):
        return self.setdefault((kind, sharp), Part(f"{kind} {sharp}"))


# Mouldings as (how far out, how high): simple, and simpler. They end inside the wall, so that there is no gap behind them
COURSE = {True: [(0, 0), (.2, .2), (.23, .35), (-.15, .37)], False: [(0, .05), (.23, .34), (-.15, .37)]}
CORNICES = {True: [(0, 0), (.34, .28), (.55, .46), (.56, .56), (-.1, .58)], False: [(0, .1), (.55, .48), (-.1, .58)]}


# --- near and mid -------------------------------------------------------------------------------
def close(on, near):
    steps = 7 if near else 5                                  # an odd number, so that no arch has a point
    main_block(on, near, steps)
    tower(on, near)
    porch(on, near, steps)
    quay(on)
    things(on, near)


def main_block(on, near, steps):
    wall, inside = on("walls"), on("walls", .4)
    for z0, z1, spring in ((0, STRING + .1, SPRING), (UPPER, CORNICE + .1, SPRING2)):
        for at, a, b, arches, deep in ((FACE, -X, -T, h.wings()[0], .7), (FACE, T, X, h.wings()[1], .7), (LEFT, 0, DEEP, SIDES, .7), (RIGHT, 0, DEEP, SIDES, .7),
                                       (BEHIND, 0, 11, ENDS[:1], .5), (BEHIND, 17, 2 * X, ENDS[1:], .5)):
            arches = [(u, HALF, spring) for u in arches]
            pierced(wall, at, a, b, z0, z1, arches, steps)
            for arch in arches:
                lining(inside, at, arch, z0, deep, steps if near else 0)
            if near or at in (LEFT, RIGHT):                   # seen through the arches of another side
                pierced(inside, at, a + (a == 0) * .7, b - (b == DEEP) * .7, z0, z1, arches, 3, deep, -1)
    for z0, z1 in ((FLOOR, STRING), (UPPER, CORNICE)):        # the verandahs: floors, and the walls of the rooms
        for s in (-1, 1):
            plate(on("rooms", .5), Frame(0, 2.7), *sorted((s * T, s * INNER)), z0, z1)
            plate(on("rooms", .5), *((Frame(-INNER, DEEP, -90), .4, DEEP - 2.7) if s < 0 else (Frame(INNER, 0, 90), 2.7, DEEP - .4)), z0, z1)
            for x0, x1, y0, y1 in ((INNER, 13.65, .35, 11.6), (T, INNER, .35, 2.7)):
                light.floor(on("rooms", .35), *sorted((s * x0, s * x1)), y0, y1, z0)
    for s in (-1, 1):
        plate(on("rooms", .35), Frame(0, .35), *sorted((s * T, s * 13.65)), 0, FLOOR)
        plate(on("rooms", .35), Frame(-13.65, 11.6, -90) if s < 0 else Frame(13.65, .35, 90), 0, 11.25, 0, FLOOR)
        plate(on("rooms", .35), Frame(0, 11.6, 180), *sorted((s * INNER, s * 13.65)), 0, FLOOR)
    for at, arches in ((FACE, h.wings()[0] + h.wings()[1]), (LEFT, SIDES), (RIGHT, SIDES), (BEHIND, ENDS)):
        for u in arches:
            on("rails").box(u - HALF, u + HALF, .13, .47, UPPER, 5.95, "", at=at, skip="lrbk" if near else "lrbkt")
    plate(wall, MIDDLE, 0, 6, 0, CORNICE + .1)
    for x, turn in ((3, 90), (-3, -90)):
        plate(wall, Frame(x, DEEP if x > 0 else DEEP + .5, turn), 0, .5, 0, CORNICE + .1)
    if near:
        on("walls").box(1.7, 4.3, -.6, 0, 0, .2, "", at=MIDDLE, skip="bk")
        for hung, wide, high, turn in WINGS:
            if turn > 14:                                     # open shutters; the others are painted on the wall
                a, b = sorted((0, wide))
                for y, way in ((.06, 1), (.065, -1)):
                    on("wings").face([hung @ Vector(p) for p in [(a, y, 0), (b, y, 0), (b, y, high), (a, y, high)][::way]], "")

    moulding(on("mouldings"), EDGE, COURSE[near], STRING)
    moulding(on("mouldings"), EDGE, CORNICES[near], CORNICE)
    for at, a, b in ((FACE, -X + CORNER, -T), (FACE, T, X - CORNER), (BEHIND, CORNER, 11), (BEHIND, 17, 2 * X - CORNER)):
        on("rails").box(a, b, .07, .57, TOP, PARAPET, "", at=at, skip="lrb" if at is FACE else "b")
    if near:
        for at, u in POSTS:
            knob(on, at.matrix(u, .32, PARAPET + .05))
    gables(on, near)
    roof(on, near)


def knob(on, at, size=1.0, sides=4):
    lathe(on("walls", .6), [(.13 * size, 0), (.2 * size, .2 * size), (0, .42 * size)] if sides else [(.19 * size, 0), (0, .4 * size)], sides or 4, "", at, math.pi / 4)


def post(on, at, u0, u1, v0, v1, z0, z1, size, near):
    """A pedestal with a knob."""
    on("walls").box(u0, u1, v0, v1, z0, z1, "", at=at, skip="b")
    knob(on, at.matrix((u0 + u1) / 2, (v0 + v1) / 2, z1 - .02), size, 4 if near else 0)


def gables(on, near):
    for at in (LEFT, RIGHT):
        for u in (0, DEEP - CORNER):
            post(on, at, u, u + CORNER, 0, CORNER, TOP, PARAPET + .12, 1.35, near)
        pointed(on("walls"), at, DEEP / 2, 5.25, TOP, 11.3, 13.5, -.1, .55)
        on("walls").box(DEEP / 2 - .41, DEEP / 2 + .41, -.17, .65, 13.3, 13.95, "", at=at, skip="b")
        lathe(on("walls", .6), [(.23, 0), (.1, .19), (.3, .5), (.11, .74), (0, .97)] if near else [(.13, 0), (.28, .5), (0, .97)], 6 if near else 4, "", at.matrix(DEEP / 2, .24, 13.94))
    pointed(on("walls"), MIDDLE, 3, 3, TOP, 11.1, 12.6, -.1, .55)
    post(on, MIDDLE, 2.63, 3.37, -.17, .63, 12.4, 12.8, 1.3, near)


def roof(on, near):
    tile, (ye, ze), (yr, zr), end, up = on("roof", .9), h.EAVES, h.RIDGE, 13.5, .1
    for y in (ye, DEEP - ye):
        light.sheet(tile, [(-end, y, ze + up), (end, y, ze + up), (end, yr, zr + up), (-end, yr, zr + up)])
    for s in (-1, 1):                                         # the short roof across them
        light.sheet(tile, [(s * 2.95, DEEP + .1, 10.85 + up), (0, DEEP + .1, 12.25 + up), (0, 7.78, 12.25 + up), (s * 2.95, 11.09, 10.85 + up)])
    if near:
        for s in (-1, 1):                                     # ridges
            light.sheet(tile, [(-end, yr + s * .24, zr + .02), (end, yr + s * .24, zr + .02), (end, yr, zr + .27), (-end, yr, zr + .27)])
            light.sheet(tile, [(s * .24, DEEP + .05, 12.26), (s * .24, 7.78, 12.26), (0, 7.78, 12.5), (0, DEEP + .05, 12.5)])


def tower(on, near):
    x, y0, y1, top = T + .1, FRONT - .1, BACK + .1, TOWER + .57
    wall, left, right = on("walls"), Frame(-x, y1, -90), Frame(x, y0, 90)
    plate(wall, Frame(0, y0), -x, x, 0, BALCONY)
    plate(on("walls", 1.2), Frame(0, y0), -x, x, BALCONY, TOWER + .1)
    for at, a, b in ((left, y1 - 2.7, y1 - y0), (right, 0, 2.7 - y0)):       # low beside the porch and in the verandah, and high above the roof
        plate(wall, at, a, b, 0, TOP + .2)
        plate(wall, at, 0, y1 - y0, TOP + .2, TOWER + .1)
    plate(wall, Frame(x, y1, 180), 0, 2 * x, 12.3, TOWER + .1)
    moulding(on("mouldings"), [(-x, 0), (-x, y0), (x, y0), (x, 0)], COURSE[near], BALCONY - .35)
    moulding(on("mouldings"), [(-x, y0), (x, y0), (x, y1), (-x, y1)], CORNICES[near], TOWER, True)
    light.floor(on("walls", .5), -x, x, y0, y1, top)
    pointed(on("walls", 1.2), Frame(0, FRONT - .5), 0, 2.45, top - .12, top + .26, top + 1.36, -.15, 1.35)
    for s in (-1, 1):
        for y in (FRONT + .05, BACK - .05):
            post(on, FACE, s * 2.95 - .34, s * 2.95 + .34, y - .34, y + .34, top, top + .5, 1.3, near)

    middle, base = Matrix.Translation((0, (FRONT + BACK) / 2, 0)), top + .31
    sides = 16 if near else 10
    lathe(on("roof", .7), [(2.88, top), (2.88, top + .15), (2.68, top + .33), *((2.67 * math.cos(t), base + 2.6 * math.sin(t)) for t in ((.35, .7, 1.0, 1.3) if near else (.5, 1.0, 1.3)))], sides, "", middle)
    cap = base + 2.5 * math.sin(1.25) - .06
    lathe(on("roof", .7), [(z, cap + up) for z, up in ([(1.02, -.1), (1.1, .1), (.44, .38), (.42, .62), (.2, .76), (.32, .95), (.07, 1.28)] if near else [(1.1, .1), (.42, .42), (.3, .95), (0, 1.3)])], 8 if near else 6, "", middle)
    thick = .075 if near else .1                              # a little too thick, so that it does not flicker
    tube(on("pole", .35), [(0, middle.translation.y, cap + 1.2), (0, middle.translation.y, 22)], thick, 4 if near else 3, "")
    lathe(on("roof", .35), [(0, 21.92), (.16, 22.07), (0, 22.24)], 4, "", middle)


def porch(on, near, steps):
    at, string = Frame(0, PORCH), BALCONY - .35
    wall, inside, deep = on("walls", 1.2), on("walls", .4), FRONT - .1 - PORCH
    left, right = Frame(-P, FRONT - .1, -90), Frame(P, PORCH, 90)
    arch = (0, 1.4, 3.95)
    pierced(wall, at, -P, P, 0, string + .1, [arch], steps + 2)
    lining(inside, at, arch, 0, 1.1, steps + 2 if near else 0)
    for side, middle in ((left, .5), (right, deep - .5)):
        small = (middle, .48, 3.7)
        pierced(wall, side, 0, deep, 0, string + .1, [small], steps)
        lining(inside, side, small, 0, .6, steps if near else 0)
    light.floor(on("walls", .6), -P + .1, P - .1, PORCH + .1, FRONT - .1, FLOOR)
    light.floor(on("walls", .6), -P - .2, P + .2, PORCH - .2, FRONT - .1, BALCONY)
    moulding(on("mouldings"), [(-P, FRONT), (-P, PORCH), (P, PORCH), (P, FRONT)], COURSE[near], string)
    if near:
        for i in range(3):
            on("walls", .8).box(-1.9 - .42 * i, 1.9 + .42 * i, PORCH - .28 - .42 * i, PORCH + .1 - .38 * (i > 0) - .42 * max(0, i - 1), 0, FLOOR - .15 * i, "", skip="bk")
    else:
        a, b, low, high = 1.9, 2.74, PORCH - 1.12, PORCH - .1
        light.sheet(on("walls", .8), [(-b, low, .05), (b, low, .05), (a, high, FLOOR), (-a, high, FLOOR)])
        for s in (-1, 1):
            light.facing(on("walls", .8), [(s * b, low, .05), (s * b, high, 0), (s * a, high, FLOOR)], (s, 0, 0))
    top = BALCONY + 1.15
    on("rails").box(-P + .55, P - .55, .11, .45, BALCONY, top, "", at=at, skip="lrb")
    for s in (-1, 1):
        x = sorted((s * (P - .11), s * (P - .45)))
        on("rails").box(*x, PORCH + .6, FRONT - .1, BALCONY, top, "", skip="fkb")
        post(on, FACE, *sorted((s * (P + .07), s * (P - .61))), PORCH - .07, PORCH + .61, BALCONY, top + .1, 1.15, near)


def quay(on, sides=True):
    x0, x1, y0, y1 = h.QUAY
    ground, edge = on("quay", .8), on("quay", .6)
    for a, b, c, d in ((x0, x1, y0, .4), (x0, .4 - X, .4, DEEP - .4), (X - .4, x1, .4, DEEP - .4), (x0, x1, DEEP - .4, y1)):      # into the arches
        light.floor(ground, a, b, c, d, 0)
    off = .16 if sides else 0
    for at, long, part in ((Frame(x0, y0), x1 - x0, on("quay front", .6)), (Frame(x1, y0, 90), y1 - y0, edge), (Frame(x1, y1, 180), x1 - x0, edge), (Frame(x0, y1, -90), y1 - y0, edge)):
        plate(part, at, 0, long, -.465 if sides else -1.05, 0)
        if sides:
            plate(part, at, -off, long + off, -1.05, -.465, -off)
            part.face([at(-off, -off, -.465), at(long + off, -off, -.465), at(long, 0, -.465), at(0, 0, -.465)], "")


# --- things on the quay -------------------------------------------------------------------------
def crates(on, numbers, sharp=1.0):
    for x, y, wide, deep, high, turn in (h.CRATES[i] for i in numbers):
        on("things", sharp).box(-wide / 2 - .01, wide / 2 + .01, -deep / 2 - .01, deep / 2 + .01, 0, high + .05, "", at=Matrix.Translation((x, y, 0)) @ Matrix.Rotation(math.radians(turn), 4, "Z"), skip="b")


def palm(on, each, bends, wide):
    """Leaves as ribbons with two sides. each: how many of the real ones become one."""
    dice = random.Random(8)
    at, size, scrap = Matrix.Translation(h.PALM) @ Matrix.Rotation(dice.uniform(0, 6), 4, "Z") @ Matrix.Scale(h.PALM_SIZE, 4), h.PALM_SIZE, Part("scrap")
    lathe(on("things"), [(.62, 0), (.94, 1.28), (0, 1.24)], 8 if each == 1 else 5, "", at, smooth=False)
    trunk = h.palm_trunk(at)
    tube(on("things", .6), [trunk[0], trunk[-1]], [.15 * size, .13 * size], 4 if each == 1 else 3, "")
    for k, (turn, lift, long) in enumerate(h.palm_leaves(dice)):
        h.palm_leaf(scrap, trunk[-1], turn, lift, long, dice)           # takes the same numbers from the dice as the real one
        if k % each:
            continue
        line, side = h.stalk(trunk[-1], turn, lift, long)
        cuts = np.linspace(0, 20, bends + 2).round().astype(int)
        rows = [(line[i], long * .30 * math.sin(math.pi * min(1, .18 + i / 20 * .78)) ** .7 * wide * (.35 if i == 0 else 1)) for i in cuts[:-1]] + [(line[-1], 0)]
        for (p, a), (q, b) in zip(rows[:-1], rows[1:]):
            pts = [p - side * a, p + side * a, q + side * b, q - side * b] if b else [p - side * a, p + side * a, q]
            under = [v - Vector((0, 0, .01)) for v in pts]
            light.sheet(on("palm", .7), pts)
            light.facing(on("palm", .7), under, (0, 0, -1))


def anchor(on, near):
    at, iron = h.ANCHOR, on("things")
    bar = lambda line, radii, sides: tube(iron, [at @ Vector(p) for p in line], radii, sides, "")
    lathe(iron, [(.30, .35), (.19, 3.2), (0, 3.22)] if near else [(.30, .3), (.19, 3.3)], 4, "", at, math.pi / 4, smooth=False)
    cuts = (-1.12, -.56, 0, .56, 1.12) if near else (-1.1, 0, 1.1)
    bar([(1.45 * math.sin(t), 0, 1.62 - 1.45 * math.cos(t)) for t in cuts], [.15 + .13 * (1 - abs(t) / 1.12) for t in cuts], 4 if near else 3)
    bar([(0, -1.15, 2.85), (0, 0, 2.85), (0, 1.15, 2.85)] if near else [(0, -1.15, 2.85), (0, 1.15, 2.85)], [.11, .18, .11] if near else .15, 4 if near else 3)
    for s in (-1, 1):                                         # flukes
        t = 1.0 * s
        p, way, inward = Vector((1.45 * math.sin(t), 0, 1.62 - 1.45 * math.cos(t))), Vector((math.cos(t) * s, 0, math.sin(t) * s)), Vector((-math.sin(t), 0, math.cos(t)))
        shape = [p - way * .42, p - way * .14 + Vector((0, .46, 0)), p + way * .62, p - way * .14 - Vector((0, .46, 0))]
        upper, under = ([at @ (q + inward * k) for q in shape] for k in (.24, .1))
        light.facing(iron, upper, at.to_3x3() @ inward)
        light.facing(iron, under, at.to_3x3() @ -inward)
        if near:
            for i in range(4):
                a, b = upper[i], upper[(i + 1) % 4]
                light.facing(iron, [a, b, under[(i + 1) % 4], under[i]], (a + b) / 2 - sum(upper, Vector()) / 4)
    if near:
        tube(on("things", .6), [at @ Vector((.24 * math.sin(a), 0, 3.42 - .24 * math.cos(a))) for a in np.linspace(0, math.tau, 7)[:-1]], .07, 3, "", closed=True)


def rope(on, near):
    """The coil is a low ring; the rest is a line, as it lies in the detailed model."""
    lathe(on("coil", .8), [(.92, .0), (.74, .36), (.5, .36), (.36, .02)], 10 if near else 6, "", Matrix.Translation((-15.4, -.36, 0)))
    line = np.array(ROPE)
    inside = np.nonzero(np.hypot(line[:, 0] + 15.4, line[:, 1] + .36) < .8)[0][0]
    tube(on("rope", .6), light.simplify(line[20:inside + 1], .05 if near else .2), .075 if near else .09, 3, "")


def things(on, near):
    crates(on, range(5))
    palm(on, 1 if near else 3, 2 if near else 1, .5 if near else .8)
    anchor(on, near)
    rope(on, near)
    lathe(on("things", .8), [(.52, 0), (.5, .56), (.34, .68), (.49, 1.08), (0, 1.3)] if near else [(.5, 0), (.42, 1.15), (0, 1.28)], 7 if near else 4, "", Matrix.Translation(h.BOLLARD))
    x, y, _ = h.MOORING
    on("things", .8).box(x - .5, x + .5, y - .42, y + .42, 0, .55, "", skip="b")


# --- far ----------------------------------------------------------------------------------------
def far(on):
    """Arches, windows and balustrades are only painted on."""
    wall = on("flat")
    plate(wall, FACE, -X, X, 0, CORNICE + .1)
    for at in (LEFT, RIGHT):
        plate(wall, at, 0, DEEP, 0, CORNICE + .1)
    plate(on("flat back"), BEHIND, 0, 2 * X, 0, CORNICE + .1)
    moulding(on("mouldings"), [(-X, 0), (X, 0), (X, DEEP), (-X, DEEP)], CORNICES[False], CORNICE, True)
    for at, a, b in ((FACE, -X, -T), (FACE, T, X), (BEHIND, 0, 11), (BEHIND, 17, 2 * X)):
        on("rails").box(a, b, .07, .57, TOP, PARAPET, "", at=at, skip="b")
    for at, middle, half, low, high in ((LEFT, DEEP / 2, 5.9, 11.1, 13.6), (RIGHT, DEEP / 2, 5.9, 11.1, 13.6), (MIDDLE, 3, 3, 11.1, 12.9)):
        pointed(on("walls"), at, middle, half, TOP, low, high, -.1, .55)
    roof(on, False)

    x, y0, y1, top = T + .1, FRONT - .1, BACK + .1, TOWER + .57
    plate(wall, Frame(0, y0), -x, x, 0, TOWER + .1)
    for at, a in ((Frame(-x, y1, -90), y1), (Frame(x, y0, 90), 0)):
        plate(on("walls"), at, a, a - y0, 0, TOP + .2)
        plate(on("walls"), at, 0, y1 - y0, TOP + .2, TOWER + .1)
    plate(on("walls"), Frame(x, y1, 180), 0, 2 * x, 12.3, TOWER + .1)
    moulding(on("mouldings"), [(-x, y0), (x, y0), (x, y1), (-x, y1)], CORNICES[False], TOWER, True)
    light.floor(on("walls", .5), -x, x, y0, y1, top)
    pointed(on("walls"), Frame(0, FRONT - .5), 0, 2.5, top - .12, top - .12, top + 1.36, -.15, 1.35)
    middle, base = Matrix.Translation((0, (FRONT + BACK) / 2, 0)), top + .31
    cap = base + 2.5 * math.sin(1.25) - .06
    lathe(on("roof", .8), [(2.9, top), *((2.72 * math.cos(t), base + 2.65 * math.sin(t)) for t in (0, .65, 1.3))], 8, "", middle)
    lathe(on("roof", .8), [(1.15, cap + .1), (.4, cap + .45), (.34, cap + .95), (0, cap + 1.35)], 4, "", middle, math.pi / 4)
    tube(on("pole", .35), [(0, middle.translation.y, cap + 1.2), (0, middle.translation.y, 22.1)], .13, 3, "")

    plate(wall, Frame(0, PORCH), -P, P, 0, BALCONY)
    for at in (Frame(-P, FRONT - .1, -90), Frame(P, PORCH, 90)):
        plate(wall, at, 0, FRONT - .1 - PORCH, 0, BALCONY)
    light.floor(on("walls", .6), -P, P, PORCH, FRONT - .1, BALCONY)
    for at, a, b in ((Frame(0, PORCH), -P, P), (Frame(-P, FRONT - .1, -90), 0, 2.1), (Frame(P, PORCH, 90), 0, 2.1)):
        on("rails").box(a, b, .0, .4, BALCONY, BALCONY + 1.15, "", at=at, skip="lrb")
    light.sheet(on("walls", .8), [(-2.5, PORCH - 1.0, 0), (2.5, PORCH - 1.0, 0), (2.1, PORCH, FLOOR), (-2.1, PORCH, FLOOR)])
    for s in (-1, 1):
        light.facing(on("walls", .8), [(s * 2.5, PORCH - 1.0, 0), (s * 2.5, PORCH, 0), (s * 2.1, PORCH, FLOOR)], (s, 0, 0))

    quay(on, False)
    crates(on, range(4), 1.5)
    palm(on, 5, 0, 1.3)
    at = h.ANCHOR
    lathe(on("things"), [(.3, .2), (.2, 3.5)], 3, "", at, smooth=False)
    tube(on("things"), [at @ Vector(p) for p in ((-1.35, 0, 1.0), (0, 0, .15), (1.35, 0, 1.0))], .24, 3, "")


# --- the detailed model -------------------------------------------------------------------------
def open_detailed():
    """Opens it, and returns where its shutters hang and how its rope lies. Shutters that stand open are taken out of a copy
    of the windows, so that the dark behind them gets painted on the wall."""
    wings, real, names = [], h.shutters, {}
    h.shutters = lambda *a: wings.extend(real(*a))            # hang them once more, to see where they go
    h.joinery(type("Any", (), {"__getitem__": lambda _, k: names.setdefault(k, bpy.data.materials.new(k))})())
    h.shutters = real
    bpy.ops.wm.open_mainfile(filepath=str(HERE / "harbour-office.blend"))
    shut = light.copy("Doors and windows", "Shut windows")
    mesh = shut.data
    middles = np.array([p.center for p in mesh.polygons])
    gone = np.zeros(len(middles), bool)
    for hung, wide, high, turn in wings:
        if turn > 14:
            m = np.array((shut.matrix_world.inverted() @ hung).inverted())
            x, y, z = (middles @ m[:3, :3].T + m[:3, 3]).T
            gone |= (x > min(0, wide) - .01) & (x < max(0, wide) + .01) & (y > .0) & (y < .13) & (z > -.02) & (z < high + .02)
    light.drop(mesh, gone)
    back = Part("Behind the rails")                           # what one sees between the balusters: shade
    for at, arches in ((FACE, h.wings()[0] + h.wings()[1]), (LEFT, SIDES), (RIGHT, SIDES), (BEHIND, ENDS)):
        for u in arches:
            plate(back, at, u - HALF, u + HALF, UPPER, 5.9, .32)
    for at, a, b in ((FACE, -X + CORNER, -T), (FACE, T, X - CORNER), (BEHIND, CORNER, 11), (BEHIND, 17, 2 * X - CORNER)):
        plate(back, at, a, b, TOP, PARAPET - .05, .32)
    plate(back, Frame(0, PORCH), -P + .3, P - .3, BALCONY, BALCONY + 1.1, .28)
    for x in (-P + .28, P - .28):
        plate(back, Frame(x, PORCH, 90), .3, 2.1, BALCONY, BALCONY + 1.1)
    corners = Part("Behind the corners")                      # and far down the verandahs at the sides
    for s in (-1, 1):
        for z0, z1 in ((FLOOR, STRING), (UPPER, CORNICE)):
            plate(corners, Frame(0, 2.7), *sorted((s * INNER, s * 13.3)), z0, z1)
            plate(corners, Frame(0, DEEP - 2.7, 180), *sorted((s * INNER, s * 13.3)), z0, z1)
    shade = h.material("behind", None, colour="#5d4a36", rough=1, grime=0, shaded=False)
    arches = Part("Behind the arches")                        # from afar and above one sees no doors there, only a dark floor
    for at, a, b in ((FACE, -X + CORNER, -T), (FACE, T, X - CORNER), (LEFT, CORNER, DEEP - CORNER), (RIGHT, CORNER, DEEP - CORNER)):
        plate(arches, at, a, b, FLOOR, STRING, 1)
        plate(arches, at, a, b, UPPER, CORNICE, 1)
    dark = h.material("dusk", None, colour="#241711", rough=1, grime=0, shaded=False)
    for part, look in ((back, shade), (corners, shade), (arches, dark)):
        light.unseen(light.made(part, look))                  # they give a colour, but no shade
    light.copy("Anchor rope")                                 # a mesh instead of a curve
    h.material("line", None, colour="#c9a66c", rough=.95, grime=.35, soil="#33200f", shaded=False)     # paler: from afar its strands and the dark between them become one
    rope_ = [tuple(p.co[:3]) for p in bpy.data.curves["Anchor rope"].splines[0].bezier_points]
    flat = bpy.data.objects.new("Flat flag", h.flags.sheet("Flat flag", *h.FLAG[1:]))
    flat.data.materials.append(bpy.data.materials["flag"])
    flat.location = (0, 0, 60)
    bpy.context.scene.collection.objects.link(flat)
    return wings, rope_


def main():
    global WINGS, ROPE
    WINGS, ROPE = open_detailed()
    asked = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    versions = {}
    for level, (_, size, shapes, squares) in LEVELS.items():
        if not set(asked) & set(LEVELS) or level in asked:
            on = Shapes()
            far(on) if level == "far" else close(on, level == "near")
            versions[level] = light.Version(on, light.Flag(*h.FLAG, squares, shapes, bpy.data.objects["Flag"].matrix_world, (0, 0, 60)), size, level == "far", ROUND)
    if "shapes" in asked:                                     # only to look at them
        keep = {o for v in versions.values() for o in v.objects}
        for o in bpy.data.objects:
            o.hide_viewport = o.hide_render = o not in keep
        return bpy.ops.wm.save_as_mainfile(filepath=str(Path(asked[-1]).resolve()), copy=True)
    for v in versions.values():
        v.arrange()
    baked = light.bake(list(versions.values()), BAKES)
    for (level, v), maps in zip(versions.items(), baked):
        v.write(OUT / f"harbour-office-{level}.glb", "harbour-office", light.finish(maps, SHADE[level]), (0, 4, 0), {"about": ABOUT, "from": LEVELS[level][0]})
        v.write_index(OUT / "index.json", "harbour-office", level, {"about": ABOUT, "levels": {k: v[0] for k, v in LEVELS.items()}, "plot": [34.7, 21.5], "top": 22.2})


if __name__ == "__main__":
    main()

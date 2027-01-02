"""Shapes for modelling a building inside Blender: walls with arches, mouldings, turned stone, louvres, tiles.

A Part collects faces in metres, each with a material, a shade and a place on its picture, and becomes one object.
A Frame is a wall seen from outside: u to the right, v into the wall, z up."""
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

TAU = 2 * math.pi


class Frame:
    """degrees: 0 for a wall that faces -y, 90 for +x, 180 for +y, -90 for -x."""
    def __init__(self, x, y, degrees=0):
        a = math.radians(degrees)
        self.x, self.y, self.c, self.s = x, y, math.cos(a), math.sin(a)

    def __call__(self, u, v, z):
        return (self.x + u * self.c - v * self.s, self.y + u * self.s + v * self.c, z)

    def matrix(self, u=0, v=0, z=0):
        return Matrix.Translation(self(u, v, z)) @ Matrix.Rotation(math.atan2(self.s, self.c), 4, "Z")


class Part:
    def __init__(self, name):
        self.name, self.points, self.faces, self.uvs, self.kinds, self.shades, self.round = name, [], [], [], [], [], []

    def face(self, pts, kind, uv=None, shade=1.0, smooth=False):
        pts = [tuple(p) for p in pts]
        if uv is None:                                        # flat on the picture, in metres
            n = np.cross(np.subtract(pts[1], pts[0]), np.subtract(pts[2], pts[0]))
            if not n.any() and len(pts) > 3:
                n = np.cross(np.subtract(pts[2], pts[0]), np.subtract(pts[3], pts[0]))
            a = np.abs(n)
            uv = [(p[0], p[1]) for p in pts] if a[2] > max(a[0], a[1]) * 1.2 else [(p[1], p[2]) for p in pts] if a[0] > a[1] else [(p[0], p[2]) for p in pts]
        start = len(self.points)
        self.points += pts
        self.faces.append(tuple(range(start, start + len(pts))))
        self.uvs += uv
        self.kinds.append(kind)
        self.shades += [shade] * len(pts)
        self.round.append(smooth)

    def box(self, x0, x1, y0, y1, z0, z1, kind, shade=1.0, at=None, skip=""):
        """at: a Frame or a Matrix that the corners go through. skip: letters of sides to leave out, b and t for bottom and top."""
        if isinstance(at, Matrix):
            go = lambda x, y, z: at @ Vector((x, y, z))
        else:
            go = at or (lambda x, y, z: (x, y, z))
        sides = {"f": [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], "r": [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)],
                 "k": [(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], "l": [(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)],
                 "t": [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], "b": [(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)]}
        for name, corners in sides.items():
            if name not in skip:
                self.face([go(*c) for c in corners], kind, shade=shade)

    def stamp(self, other, matrix, shade=1.0):
        """Puts a copy of another part here."""
        start, m = len(self.points), np.array(matrix)
        self.points += map(tuple, np.array(other.points) @ m[:3, :3].T + m[:3, 3])
        self.faces += [tuple(i + start for i in f) for f in other.faces]
        self.uvs += other.uvs
        self.kinds += other.kinds
        self.shades += [s * shade for s in other.shades]
        self.round += other.round

    def make(self, collection, materials, bevel=0.0, weld=True):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.points, [], self.faces)
        kinds = sorted(set(self.kinds))
        for k in kinds:
            mesh.materials.append(materials[k])
        mesh.polygons.foreach_set("material_index", [kinds.index(k) for k in self.kinds])
        mesh.polygons.foreach_set("use_smooth", self.round)
        mesh.uv_layers.new(name="metres").uv.foreach_set("vector", np.array(self.uvs, np.float32).ravel())
        shade = np.repeat(np.array(self.shades, np.float32)[:, None], 4, 1)
        shade[:, 3] = 1
        mesh.color_attributes.new("shade", "BYTE_COLOR", "CORNER").data.foreach_set("color", shade.ravel())
        if weld:
            bm = bmesh.new()
            bm.from_mesh(mesh)
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=.0008)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(mesh)
            bm.free()
        o = bpy.data.objects.new(self.name, mesh)
        collection.objects.link(o)
        if bevel:
            b = o.modifiers.new("edges", "BEVEL")
            b.width, b.segments, b.limit_method, b.angle_limit, b.harden_normals = bevel, 1, "ANGLE", math.radians(50), False
        return o


# --- walls --------------------------------------------------------------------------------------
def wall(part, at, u0, u1, z0, z1, thick, openings, kind="stone", steps=14, inside=None):
    """A wall with round arches in it. openings: [(middle, half the width, bottom, where the arch starts)]"""
    inside = inside or kind

    def both(a, b, low, high):
        if b - a > 1e-4 and high - low > 1e-4:
            part.face([at(a, 0, low), at(b, 0, low), at(b, 0, high), at(a, 0, high)], kind)
            part.face([at(b, thick, low), at(a, thick, low), at(a, thick, high), at(b, thick, high)], inside)

    def flat(a, b, z, kind):
        part.face([at(a, 0, z), at(b, 0, z), at(b, thick, z), at(a, thick, z)], kind)
    levels = sorted({z0, z1, *(z for _, _, low, spring in openings for z in (low, spring))})
    cur = u0
    for middle, half, low, spring in [*sorted(openings), (u1, 0, z0, z0)]:
        for a, b in zip(levels[:-1], levels[1:]):
            both(cur, middle - half, a, b)
        if middle - half > cur:
            flat(cur, middle - half, z1, kind)
        if not half:
            break
        both(middle - half, middle + half, z0, low)
        flat(middle - half, middle + half, low, kind)
        arc = [(middle - half * math.cos(t), spring + half * math.sin(t)) for t in np.linspace(0, math.pi, steps + 1)]
        for (a, za), (b, zb) in zip(arc[:-1], arc[1:]):
            part.face([at(a, 0, za), at(b, 0, zb), at(b, 0, z1), at(a, 0, z1)], kind)
            part.face([at(b, thick, zb), at(a, thick, za), at(a, thick, z1), at(b, thick, z1)], inside)
            part.face([at(a, 0, za), at(a, thick, za), at(b, thick, zb), at(b, 0, zb)], kind, smooth=True)
            flat(a, b, z1, kind)
        for a, b in zip(levels[:-1], levels[1:]):
            if low <= a and b <= spring:
                for u in (middle - half, middle + half):
                    part.face([at(u, 0, a), at(u, thick, a), at(u, thick, b), at(u, 0, b)], kind)
        cur = middle + half
    for a, b in zip(levels[:-1], levels[1:]):
        for u in (u0, u1):
            part.face([at(u, 0, a), at(u, thick, a), at(u, thick, b), at(u, 0, b)], kind)


def sweep(part, path, profile, kind="trim", closed=False, z=0.0, shade=1.0):
    """A moulding along a path. Outside is on its right. profile: [(how far out, height)] from the bottom up."""
    path = [Vector(p) for p in path]
    count = len(path)
    ways = [(path[(i + 1) % count] - path[i]).normalized() for i in range(count)]
    out = []
    for i in range(count):
        before, after = (ways[i - 1] if closed or i else ways[0]), (ways[i] if closed or i < count - 1 else ways[count - 2])
        a, b = Vector((before.y, -before.x)), Vector((after.y, -after.x))
        out.append((a + b) / (1 + a.dot(b)))
    ring = lambda i: [(*(path[i] + out[i] * far), z + up) for far, up in profile]
    high = np.cumsum([0, *(math.dist(a, b) for a, b in zip(profile[:-1], profile[1:]))])
    along = 0
    for i in range(count if closed else count - 1):
        k = (i + 1) % count
        a, b, long = ring(i), ring(k), (path[k] - path[i]).length
        for j in range(len(profile) - 1):
            part.face([a[j], b[j], b[j + 1], a[j + 1]], kind, [(along, high[j]), (along + long, high[j]), (along + long, high[j + 1]), (along, high[j + 1])], shade)
        along += long
    if not closed:
        part.face(ring(0), kind, shade=shade)
        part.face(ring(count - 1)[::-1], kind, shade=shade)


def around(part, at, u0, u1, v0, v1, z, profile, kind="trim", shade=1.0):
    """A moulding all round a pier."""
    sweep(part, [at(u0, v0, 0)[:2], at(u1, v0, 0)[:2], at(u1, v1, 0)[:2], at(u0, v1, 0)[:2]], profile, kind, True, z, shade)


def arc_band(part, at, middle, spring, inner, outer, front, back, kind="trim", steps=16, start=0.0, end=math.pi, shade=1.0, legs=None):
    """A flat band around an arch. legs: how far down it goes on with straight sides."""
    pts = [(-math.cos(t), math.sin(t)) for t in np.linspace(start, end, steps + 1)]
    line = [(middle + x * inner, spring + y * inner, middle + x * outer, spring + y * outer) for x, y in pts]
    if legs is not None:
        line = [(middle - inner, legs, middle - outer, legs), *line, (middle + inner, legs, middle + outer, legs)]
    for (a, za, c, zc), (b, zb, d, zd) in zip(line[:-1], line[1:]):
        part.face([at(a, front, za), at(b, front, zb), at(d, front, zd), at(c, front, zc)], kind, shade=shade)
        part.face([at(c, front, zc), at(d, front, zd), at(d, back, zd), at(c, back, zc)], kind, shade=shade, smooth=True)
        part.face([at(a, front, za), at(b, front, zb), at(b, back, zb), at(a, back, za)], kind, shade=shade, smooth=True)
    for a, za, c, zc in (line[0], line[-1]):
        part.face([at(a, front, za), at(c, front, zc), at(c, back, zc), at(a, back, za)], kind, shade=shade)


def voussoirs(part, at, middle, spring, half, band=.26, proud=.05, count=9, dice=random):
    """The stones of an arch, with a keystone and a moulding around them."""
    for i in range(count):
        key = i == count // 2
        gap = .008 / half
        a, b = math.pi * i / count + gap, math.pi * (i + 1) / count - gap
        if key:
            a, b = a + .01, b - .01
        r0, r1, v = (half - .035, half + band + .13, -proud - .07) if key else (half, half + band, -proud)
        arc_band(part, at, middle, spring, r0, r1, v, .01, "trim", 2, a, b, dice.uniform(.86, 1.04))
    arc_band(part, at, middle, spring, half + band, half + band + .07, -proud - .045, .01, "trim", 18)


def rake(part, at, u0, z0, u1, z1, section, kind="trim"):
    """A beam that slopes: coping of a gable. section: [(v, height)], all round."""
    a, b = ([at(u, v, z + up) for v, up in section] for u, z in ((u0, z0), (u1, z1)))
    for i in range(len(section)):
        k = (i + 1) % len(section)
        part.face([a[i], b[i], b[k], a[k]], kind)
    part.face(a, kind)
    part.face(b[::-1], kind)


def gable(part, at, middle, half, low, edge, top, thick, coping=.3, over=.12, kind="stone", frame=True):
    """A wall with a point, from low to edge at its ends and to top in the middle, under a moulded coping."""
    for v, turn in ((0, 1), (thick, -1)):
        for s in (-1, 1):
            part.face([at(middle + s * half, v, low), at(middle, v, low), at(middle, v, top), at(middle + s * half, v, edge)][::turn * s], kind)
    for s in (-1, 1):
        part.face([at(middle + s * half, 0, low), at(middle + s * half, thick, low), at(middle + s * half, thick, edge), at(middle + s * half, 0, edge)], kind)
        ends = (middle + s * (half + .02), edge - .02, middle, top)
        rake(part, at, *ends, [(-over, 0), (-over, coping), (thick + .06, coping), (thick + .06, 0)])
        rake(part, at, *ends, [(-over * .5, -.14), (-over * .5, .02), (thick, .02), (thick, -.14)])
        if frame:                                             # a flat border inside, so that the middle lies deeper
            slope = (top - edge) / half
            inner = half * .84
            rake(part, at, middle + s * inner, edge + slope * (half - inner) - .50, middle, top - .50, [(-.07, 0), (-.07, .2), (.01, .2), (.01, 0)])
    if frame:
        part.box(middle - half * .84, middle + half * .84, -.07, .01, low + .1, low + .28, "trim", at=at)


# --- turned and bent things ---------------------------------------------------------------------
def lathe(part, profile, sides=10, kind="trim", at=Matrix(), turn=0.0, smooth=True, shade=1.0):
    """profile: [(radius, height)] from the bottom up."""
    long = np.cumsum([0, *(math.dist(a, b) for a, b in zip(profile[:-1], profile[1:]))])
    spot = lambda r, z, i: at @ Vector((r * math.cos(turn + TAU * i / sides), r * math.sin(turn + TAU * i / sides), z))
    wide = max(r for r, _ in profile)
    for j, ((r0, z0), (r1, z1)) in enumerate(zip(profile[:-1], profile[1:])):
        for i in range(sides):
            pts = [spot(r0, z0, i), spot(r0, z0, i + 1), spot(r1, z1, i + 1), spot(r1, z1, i)]
            uv = [(TAU * wide * i / sides, long[j]), (TAU * wide * (i + 1) / sides, long[j]), (TAU * wide * (i + 1) / sides, long[j + 1]), (TAU * wide * i / sides, long[j + 1])]
            if r0 < 1e-5:
                pts, uv = pts[1:], uv[1:]
            elif r1 < 1e-5:
                pts, uv = pts[:3], uv[:3]
            part.face(pts, kind, uv, shade, smooth)


def tube(part, line, radii, sides=8, kind="iron", shade=1.0, closed=False, smooth=True):
    """A round bar or rope along a line."""
    line = [Vector(p) for p in line]
    radii = [radii] * len(line) if isinstance(radii, (int, float)) else radii
    count, rings, up, long = len(line), [], None, 0
    for i, p in enumerate(line):
        way = (line[(i + 1) % count] - line[i - 1]) if closed or 0 < i < count - 1 else (line[1] - line[0] if i == 0 else line[-1] - line[-2])
        way.normalize()
        up = way.orthogonal().normalized() if up is None else (up - way * up.dot(way)).normalized()
        side = way.cross(up)
        rings.append([p + (up * math.cos(TAU * k / sides) + side * math.sin(TAU * k / sides)) * radii[i] for k in range(sides)])
    for i in range(count if closed else count - 1):
        a, b = rings[i], rings[(i + 1) % count]
        step = (line[(i + 1) % count] - line[i]).length
        for k in range(sides):
            n, w = (k + 1) % sides, TAU * radii[i] / sides
            part.face([a[k], a[n], b[n], b[k]], kind, [(k * w, long), ((k + 1) * w, long), ((k + 1) * w, long + step), (k * w, long + step)], shade, smooth)
        long += step
    if not closed:
        part.face(rings[0][::-1], kind, shade=shade)
        part.face(rings[-1], kind, shade=shade)


# --- windows ------------------------------------------------------------------------------------
def half_disc(part, at, middle, spring, r, v, kind, steps=14):
    arc = [(middle - r * math.cos(t), spring + r * math.sin(t)) for t in np.linspace(0, math.pi, steps + 1)]
    for (a, za), (b, zb) in zip(arc[:-1], arc[1:]):
        part.face([at(middle, v, spring), at(b, v, zb), at(a, v, za)], kind)


def louvres(part, at, u0, u1, z0, z1, v, kind="green", step=.1, wide=None, shade=1.0, dice=None, wear=0.0):
    """Slats that slope outwards. wide: where they begin and end at a height, for a round top.
    wear: the share of slats that are gone. Half as many again hang from one end. None are broken: a slat is whole or missing."""
    wide = wide or (lambda z: (u0, u1))
    for z in np.arange(z0, z1 - step * .5, step):
        (a, b), (c, d) = wide(z), wide(z + step)
        if b - a < .06:
            continue
        left, right, tone = z, z, shade
        if dice:
            luck, end, tone = dice.random(), dice.random() < .5, shade * dice.uniform(.86, 1.08)
            if luck < wear:
                continue
            if luck < 1.5 * wear:                             # not so far that it cuts into the next
                left, right = (z - dice.uniform(.03, .07), z) if end else (z, z - dice.uniform(.03, .07))
        front, back = [(a, v, left), (b, v, right)], [(d, v + .05, right + step), (c, v + .05, left + step)]
        up = lambda pts: [(x, y, h + .018) for x, y, h in pts]
        sides = [up(front + back), (front + back)[::-1], front + up(front)[::-1], back + up(back)[::-1]]
        for pts in sides:
            part.face([at(*q) for q in pts], kind, [(x, h) for x, _, h in pts], tone)


def leaf(part, at, u0, u1, z0, z1, v, kind="green", rail=.075, shade=1.0, dice=None, wear=0.0):
    """One wing of a louvred shutter."""
    deep, m = (v - .02, v + .045), z0 + (z1 - z0) * .45
    for a, b, c, d in ((u0, u0 + rail, z0, z1), (u1 - rail, u1, z0, z1), (u0 + rail, u1 - rail, z0, z0 + rail * 1.5), (u0 + rail, u1 - rail, z1 - rail, z1), (u0 + rail, u1 - rail, m, m + rail)):
        part.box(a, b, *deep, c, d, kind, shade, at)
    for a, b in ((z0 + rail * 1.5, m), (m + rail, z1 - rail)):
        louvres(part, at, u0 + rail, u1 - rail, a, b, v - .005, kind, shade=shade, dice=dice, wear=wear)


def shutters(part, at, middle, low, spring, half, v, dice):
    """Old green shutters under a round head with louvres of its own. Each wing is shut, ajar, open or gone, and has lost some slats. Behind them it is dark.
    Returns where the wings hang: [(matrix, which way and how wide, how high, how far open in degrees)]"""
    arc_band(part, at, middle, spring, half - .08, half, v - .05, v + .08, "green", 14, legs=low)
    part.box(middle - half, middle + half, v - .05, v + .06, spring - .05, spring + .05, "green", at=at)
    part.box(middle - .04, middle + .04, v - .045, v + .05, spring, spring + half - .05, "green", at=at)
    deep = v + .28                                            # inside the thickness of the wall
    half_disc(part, at, middle, spring, half, deep, "dark")
    part.face([at(middle - half, deep, low), at(middle + half, deep, low), at(middle + half, deep, spring), at(middle - half, deep, spring)], "dark")
    wear, wide, high, wings = dice.choice((.03, .06, .12, .22)), half - .09, spring - .06 - low - .02, []
    for s in (-1, 1):
        def reach(z, s=s):
            r = math.sqrt(max((half - .04) ** 2 - (z - spring) ** 2, 0))      # into the frame, which hides the ends
            return sorted((middle + s * .03, middle + s * max(r, .03)))
        louvres(part, at, 0, 0, spring + .05, spring + half, v - .005, "green", wide=reach, dice=dice, wear=wear * .6)
        if dice.random() < .08:
            continue
        turn = dice.choice((0, 0, dice.uniform(6, 22), dice.uniform(30, 75), dice.uniform(84, 104)))      # further would touch the stone
        drop = dice.uniform(1, 2.4) if turn > 60 and dice.random() < .4 else 0       # off its upper hinge
        wing = Part("wing")
        leaf(wing, lambda u, y, z: (u, y, z), *sorted((0, -s * wide)), 0, high, .05, shade=dice.uniform(.82, 1.08), dice=dice, wear=wear)
        hung = at.matrix(middle + s * (half - .08), v - .05, low + .02) @ Matrix.Rotation(math.radians(s * turn), 4, "Z") @ Matrix.Rotation(math.radians(-s * drop), 4, "Y")
        part.stamp(wing, hung)
        wings.append((hung, -s * wide, high, turn))
    return wings


def glazed(part, at, middle, low, spring, half, v, kind="green", panel=.8, bars=3, shade=1.0):
    """Glass doors or a tall window, with a fan light in the arch."""
    arc_band(part, at, middle, spring, half - .09, half, v - .05, v + .08, kind, 16, legs=low, shade=shade)
    part.box(middle - half, middle + half, v - .06, v + .06, spring - .06, spring + .05, kind, shade, at)
    part.box(middle - .06, middle + .06, v - .05, v + .05, low, spring, kind, shade, at)
    half_disc(part, at, middle, spring, half - .05, v + .03, "glass")
    part.face([at(middle - half, v + .03, low), at(middle + half, v + .03, low), at(middle + half, v + .03, spring), at(middle - half, v + .03, spring)], "glass")
    for t in np.linspace(0, math.pi, 5)[1:-1]:
        r0, r1 = .22 * half, half - .07
        a, b = ((middle - math.cos(t) * r, spring + math.sin(t) * r) for r in (r0, r1))
        tube(part, [at(a[0], v, a[1]), at(b[0], v, b[1])], .022, 4, kind, shade, smooth=False)
    arc_band(part, at, middle, spring, .18 * half, .26 * half, v - .02, v + .03, kind, 8, shade=shade)
    for s in (-1, 1):
        a, b = sorted((middle + s * .06, middle + s * (half - .09)))
        part.box(a, b, v - .03, v + .05, low, low + panel, kind, shade, at)
        part.box(a + .08, b - .08, v - .05, v, low + .14, low + panel - .1, kind, shade * .9, at)
        m = (a + b) / 2
        part.box(m - .018, m + .018, v - .02, v + .03, low + panel, spring - .06, kind, shade, at)
        for z in np.linspace(low + panel, spring - .06, bars + 2)[1:-1]:
            part.box(a, b, v - .02, v + .03, z - .018, z + .018, kind, shade, at)


# --- roofs --------------------------------------------------------------------------------------
def tile():
    """One half-round tile and the hollow beside it: 1 wide and 1 up the slope, to be scaled. Its lower end lies over the next."""
    t = Part("tile")
    cover = [(-.34 * math.cos(a), .30 * math.sin(a)) for a in np.linspace(0, math.pi, 7)]
    line = lambda y, lift, size: [(x * size, y, z * size + lift) for x, z in cover]
    low, high = line(-.10, .10, 1.06), line(1.0, 0, .9)
    for i in range(6):
        t.face([low[i], low[i + 1], high[i + 1], high[i]], "tile", [(i * .05, 0), (i * .05 + .05, 0), (i * .05 + .05, .4), (i * .05, .4)], smooth=True)
    inner = [(x * .8, y, z * .74 + .01) for x, y, z in low]
    for i in range(6):
        t.face([low[i + 1], low[i], inner[i], inner[i + 1]], "tile", shade=.8)
    t.face([*reversed([(x, y + .01, z) for x, y, z in inner])], "gap")
    pan = [(.30, .02), (.42, -.07), (.5, -.09), (.58, -.07), (.70, .02)]
    for (a, za), (b, zb) in zip(pan[:-1], pan[1:]):
        t.face([(a, -.1, za + .07), (b, -.1, zb + .07), (b, 1, zb), (a, 1, za)], "tile", shade=.72, smooth=True)
    return t


TILE = tile()


def tiles(part, origin, along, up, wide, long, dice, pitch=.36, course=.44, skip=None):
    """A slope of tiles. origin: its lower left corner; along, up: directions; skip(x, y): where there are none."""
    along, up = Vector(along).normalized(), Vector(up).normalized()
    out = along.cross(up)
    columns, rows = round(wide / pitch), math.ceil(long / course)
    pitch = wide / columns
    for c in range(columns):
        for r in range(rows):
            x, y = (c + .5) * pitch, r * course
            if skip and skip(x, y):
                continue
            a = dice.gauss(0, .018)
            m = Matrix.Translation(Vector(origin) + along * (x + dice.gauss(0, .006)) + up * (y + dice.gauss(0, .012)) + out * abs(dice.gauss(.05, .008)))
            m = m @ Matrix((along, up, out)).transposed().to_4x4() @ Matrix.Rotation(a, 4, "Z") @ Matrix.Diagonal((pitch, course, pitch, 1))
            part.stamp(TILE, m, dice.choice((.62, .78, .88, .95, 1, 1, 1.08, 1.18)) * dice.uniform(.92, 1.06))


def ridge(part, a, b, dice, r=.17, step=.5, kind="tile"):
    """Round tiles along a ridge or a hip."""
    a, b = Vector(a), Vector(b)
    count = max(round((b - a).length / step), 1)
    way = (b - a).normalized()
    side = way.cross(Vector((0, 0, 1))).normalized()
    up = side.cross(way)
    for i in range(count):
        p, q = a.lerp(b, i / count) - way * .05, a.lerp(b, (i + 1) / count)
        shade = dice.uniform(.72, 1.1)
        ring = lambda m, r: [m + side * math.cos(t) * r + up * (math.sin(t) * r + .02) for t in np.linspace(-.25, math.pi + .25, 8)]
        low, high = ring(p, r * 1.1), ring(q, r * .93)
        for k in range(7):
            part.face([low[k], high[k], high[k + 1], low[k + 1]], kind, shade=shade, smooth=True)
        part.face(low, kind, shade=shade * .7)

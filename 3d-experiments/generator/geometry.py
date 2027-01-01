"""Plan geometry: tidying outlines, moving walls in and out, and roofs over any shape.

Outlines are anticlockwise lists of (x, y) in metres. Edge i runs from corner i to corner i + 1,
and the outside is on its right.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import shapely
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union


def sub(a, b):
    return a[0] - b[0], a[1] - b[1]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def unit(a, b):
    d = math.dist(a, b)
    return (b[0] - a[0]) / d, (b[1] - a[1]) / d


def along(p, d, s, n=(0, 0), t=0.0):
    return p[0] + d[0] * s + n[0] * t, p[1] + d[1] * s + n[1] * t


def ring(points):
    """Anticlockwise, without a repeated last corner."""
    points = [tuple(map(float, p[:2])) for p in points]
    if points[0] == points[-1]:
        points = points[:-1]
    return points if sum(cross(a, b) for a, b in zip(points, points[1:] + points[:1])) > 0 else points[::-1]


# --- tidying ---------------------------------------------------------------------------------
def main_angle(points):
    """The direction most of the walls keep to, in radians, between 0 and 90 degrees."""
    x = y = 0
    for a, b in zip(points, points[1:] + points[:1]):
        t, length = math.atan2(b[1] - a[1], b[0] - a[0]), math.dist(a, b)
        x += length * math.cos(4 * t)
        y += length * math.sin(4 * t)
    return (math.atan2(y, x) / 4) % (math.pi / 2)


def tidy(points, smallest=.7, square=14):
    """Drop tiny edges and straighten nearly square corners (within `square` degrees)."""
    points = ring(points)
    if not Polygon(points).is_valid:
        fixed = Polygon(points).buffer(0)
        points = ring(max(getattr(fixed, "geoms", [fixed]), key=lambda g: g.area).exterior.coords)
    points = ring(Polygon(points).simplify(.25).exterior.coords)
    base = main_angle(points)
    lines = []                                            # (point, direction) per wall
    for a, b in zip(points, points[1:] + points[:1]):
        length = math.dist(a, b)
        if length < smallest and len(points) - 1 > 3:
            continue
        t = math.atan2(b[1] - a[1], b[0] - a[0])
        near = base + round((t - base) / (math.pi / 2)) * math.pi / 2
        if abs(t - near) < math.radians(square):
            t = near
        lines.append((((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), (math.cos(t), math.sin(t)), length))
    merged = []                                           # neighbours that now lie on one line become one wall
    for line in lines:
        if merged and same_line(merged[-1], line, smallest):
            merged[-1] = join(merged[-1], line)
        else:
            merged.append(line)
    if len(merged) > 3 and same_line(merged[-1], merged[0], smallest):
        merged[0] = join(merged.pop(), merged[0])
    out = []
    for (p, d, _), (q, e, _) in zip(merged[-1:] + merged[:-1], merged):
        turn = cross(d, e)
        if abs(turn) < .05:                               # a step between parallel walls
            middle = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
            s, t = dot(sub(middle, p), d), dot(sub(middle, q), e)
            out += [along(p, d, s), along(q, e, t)]
        else:
            out.append(along(p, d, cross(sub(q, p), e) / turn))
    good = Polygon(out)
    if not good.is_valid or good.area < Polygon(points).area * .7:
        return points                                     # better rough than wrong
    return ring(out)


def same_line(a, b, slack):
    return dot(a[1], b[1]) > .999 and abs(cross(a[1], sub(b[0], a[0]))) < slack


def join(a, b):
    total = a[2] + b[2]
    return tuple((p * a[2] + q * b[2]) / total for p, q in zip(a[0], b[0])), a[1], total


# --- outlines that remember what each wall is ------------------------------------------------------
@dataclass(frozen=True)
class Wall:
    """What is known about one edge of an outline."""
    role: str = "side"                                    # front, side, rear or court
    shared: bool = False                                  # touches the neighbour: no openings, no eaves
    main: bool = False                                    # the front door is here
    key: str = ""                                         # stays the same when the wall is moved


@dataclass
class Outline:
    points: list
    walls: list = field(default_factory=list)

    def __len__(self):
        return len(self.points)

    def edge(self, i):
        return self.points[i], self.points[(i + 1) % len(self.points)]

    def edges(self):
        return [(*self.edge(i), self.walls[i]) for i in range(len(self.points))]

    def polygon(self):
        return Polygon(self.points)

    def inset(self, amount):
        """Move each wall inwards by amount(wall), or outwards if negative."""
        moves = [amount(w) for w in self.walls]
        if not any(moves):
            return Outline(list(self.points), list(self.walls))
        lines = []
        for (a, b, _), m in zip(self.edges(), moves):
            d = unit(a, b)
            lines.append((along(a, d, 0, (-d[1], d[0]), m), d))
        points, walls, n = [], [], len(self.points)
        for i in range(n):
            (p, d), (q, e) = lines[i - 1], lines[i]
            turn = cross(d, e)
            if abs(turn) < .02:
                corner = self.points[i]
                one, two = along(p, d, dot(sub(corner, p), d)), along(q, e, dot(sub(corner, q), e))
                if math.dist(one, two) > .01:
                    points.append(one)
                    walls.append(replace(self.walls[i], main=False, role="side", key=self.walls[i].key + "'"))
                points.append(two)
            else:
                points.append(along(p, d, cross(sub(q, p), e) / turn))
            walls.append(self.walls[i])
        return Outline(points, walls)


def triangles(area):
    """Anticlockwise triangles [(x, y)] * 3 that fill a polygon with holes."""
    out = []
    for part in getattr(area, "geoms", [area]):
        if part.geom_type != "Polygon" or part.area < 1e-6:
            continue
        for t in shapely.constrained_delaunay_triangles(part).geoms:
            corners = list(orient(t).exterior.coords)[:3]
            if t.area > 1e-7:
                out.append(corners)
    return out


# --- roofs ------------------------------------------------------------------------------------------------
@dataclass
class RoofFace:
    a: tuple
    d: tuple                                              # along the eaves
    n: tuple                                              # up the slope, seen from above
    area: object                                          # shapely polygon, seen from above
    wall: Wall = None

    def rise(self, p):
        """Distance in from the eaves; times the slope this is the height."""
        return dot(sub(p, self.a), self.n)


def roof(outline, courts=(), limit=None, gables=(), keep=False):
    """One face per wall, meeting as on a hipped roof: the outline shrinks inwards at an even speed,
    and each wall sweeps out its face. `limit` cuts the top off flat; returns (faces, flat top).
    `gables`: numbers of the walls that should end in a gable instead, where the shape allows it.
    `keep`: also return faces that came to nothing, so that they can be counted.
    """
    area = orient(Polygon(outline.points, [c.points for c in courts]))
    faces = []
    for shape in (outline, *courts):
        for a, b, wall in shape.edges():
            d = unit(a, b)
            faces.append(RoofFace(a, d, (-d[1], d[0]), None, wall))
    lengths = [math.dist(a, b) for shape in (outline, *courts) for a, b, _ in shape.edges()]
    deepest = shapely.maximum_inscribed_circle(area).length
    top = min(limit or deepest, deepest)

    def strips(t):
        """What is left of each wall once the outline has shrunk by t, and which wall follows which."""
        found, next_to = {}, []
        left = area.buffer(-t, join_style="mitre", mitre_limit=30)
        for part in getattr(left, "geoms", [left]):
            if part.is_empty:
                continue
            part = orient(part)
            for loop in (part.exterior, *part.interiors):
                corners, order = straight(list(loop.coords)[:-1]), []
                for p, q in zip(corners, corners[1:] + corners[:1]):
                    if math.dist(p, q) < 2e-3:
                        continue
                    d, best = unit(p, q), None
                    for i, f in enumerate(faces):
                        if dot(d, f.d) > .9999 and abs(f.rise(p) - t) < 4e-3:
                            s, e = sorted((dot(sub(p, f.a), f.d), dot(sub(q, f.a), f.d)))
                            away = max(0, s - lengths[i], -e)
                            if best is None or away < best[0]:
                                best = (away, i, s)
                    if best:
                        found.setdefault(best[1], []).append((best[2], p, q))
                        order.append(best[1])
                next_to += zip(order, order[1:] + order[:1])
        return {i: [(p, q) for _, p, q in sorted(v)] for i, v in found.items()}, tuple(sorted(next_to))

    def kind(t):
        return strips(t)[1]

    tiny = 2e-4
    steps = [tiny + (top - 2 * tiny) * i / 90 for i in range(91)]
    kinds, times = [kind(t) for t in steps], [0.0]
    for i in range(90):
        start, first = steps[i], kinds[i]
        while first != kinds[i + 1]:                      # something met or split here: find out when
            lo, hi = start, steps[i + 1]
            for _ in range(16):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if kind(mid) == first else (lo, mid)
            times.append(hi)
            start = hi + tiny                             # and whether something else follows at once
            if start >= steps[i + 1]:
                break
            first = kind(start)
    times.append(top)
    pieces = [[] for _ in faces]
    for t0, t1 in zip(times, times[1:]):
        if t1 - t0 < 4 * tiny:
            continue
        low, high = strips(t0 + tiny)[0], strips(t1 - tiny)[0]
        for i, group in low.items():
            ends = high.get(i)
            if not ends:                                  # the face closes to a point here
                ends = [(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2),) * 2 for p, q in group]
            for (p, q), (r, s) in zip(group, ends):
                pieces[i].append(Polygon([p, q, s, r]))
    for f, parts in zip(faces, pieces):
        good = [p.buffer(0) for p in parts if p.area > 1e-5]
        f.area = unary_union([p.buffer(6e-4, join_style="mitre") for p in good]).simplify(.004) if good else Polygon()
    n = len(outline)
    for i in gables:
        make_gable(faces, i, (i - 1) % n, (i + 1) % n)
    flat = area.buffer(-top, join_style="mitre", mitre_limit=30) if limit and limit < deepest - .01 else None
    return [f for f in faces if keep or not f.area.is_empty], flat


def is_end(faces, i, before, after):
    """Whether wall i carries a plain triangle between two square corners, so that it can be a gable."""
    f = faces[i]
    if f.area.geom_type != "Polygon" or f.area.is_empty or abs(dot(f.d, faces[before].d)) > .2 or abs(dot(f.d, faces[after].d)) > .2:
        return False
    return len(f.area.simplify(.03).exterior.coords) == 4


def roof_depth(outline, courts=()):
    """Greatest distance from the eaves."""
    return shapely.maximum_inscribed_circle(Polygon(outline.points, [c.points for c in courts])).length


def gable_ends(outline, courts=()):
    """Keys of the walls whose roof face is a plain triangle, so that it could be a gable."""
    faces, n = roof(outline, courts, keep=True)[0], len(outline)
    return {outline.walls[i].key for i in range(n) if not faces[i].area.is_empty and is_end(faces, i, (i - 1) % n, (i + 1) % n)}


def straight(corners):
    """Without the corners that lie on a straight line."""
    return [c for b, c, d in zip(corners[-1:] + corners[:-1], corners, corners[1:] + corners[:1])
            if math.dist(b, c) > 1e-9 and math.dist(c, d) > 1e-9 and abs(cross(unit(b, c), unit(c, d))) > 1e-4]


def make_gable(faces, i, before, after):
    if not is_end(faces, i, before, after):
        return False
    f = faces[i]
    corners = list(f.area.simplify(.03).exterior.coords)[:3]
    peak = max(corners, key=f.rise)
    a, b = sorted((c for c in corners if c is not peak), key=lambda c: dot(sub(c, f.a), f.d))
    foot = along(f.a, f.d, dot(sub(peak, f.a), f.d))
    faces[before].area = unary_union([faces[before].area, Polygon([a, foot, peak]).buffer(1e-3, join_style="mitre")]).simplify(.004)
    faces[after].area = unary_union([faces[after].area, Polygon([foot, b, peak]).buffer(1e-3, join_style="mitre")]).simplify(.004)
    f.area = Polygon()
    return True


def crests(faces):
    """Ridges and hips: [(p, q, face, face)], where two faces meet and water runs off both."""
    out = []
    for i, f in enumerate(faces):
        for g in faces[i + 1:]:
            m = (f.n[0] - g.n[0], f.n[1] - g.n[1])        # the planes meet where p.m = c
            size = math.hypot(*m)
            if size < .02 or f.area.distance(g.area) > .01:
                continue
            m, c = (m[0] / size, m[1] / size), (dot(f.a, f.n) - dot(g.a, g.n)) / size
            line = (-m[1], m[0])
            shared = f.area.buffer(.01).intersection(g.area.buffer(.01))
            for part in getattr(shared, "geoms", [shared]):
                if part.geom_type != "Polygon":
                    continue
                inside = f.area.representative_point()
                here = (inside.x, inside.y)
                if f.rise(here) > g.rise(here):           # a valley
                    continue
                s = [dot(p, line) for p in part.exterior.coords]
                near = [abs(dot(p, m) - c) for p in part.exterior.coords]
                if max(near) > .1 or max(s) - min(s) < .3:
                    continue
                p, q = [(m[0] * c + line[0] * t, m[1] * c + line[1] * t) for t in (min(s) + .01, max(s) - .01)]
                out.append((p, q, f, g))
    return out

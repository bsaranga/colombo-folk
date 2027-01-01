"""Divides the land between the streets into plots, and plots into parcels.

Plot: a piece of land with streets, water, railway or open green all around it.
Parcel: a piece of a plot for one building, with its front on a street.

Everything is in metres east and north of the region's middle. What stands on the land
today is ignored, except landmarks: each keeps a parcel of its own.
"""
from __future__ import annotations

import importlib
import math
import random
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient

PAVEMENT = 1.5             # metres beside the carriageway that belong to the street
TRACK = 5                  # metres from the middle of a railway track to the nearest plot
GREEN = ("park", "pitch", "wood", "wetland", "sand", "stone")       # ground that stays open
NARROW = 7                 # land narrower than this between streets is no plot
SMALLEST = 250             # square metres
AROUND = 5                 # metres of its own ground around a landmark
GRID = .01                 # metres; corners are rounded to this, or the geometry library trips over hairlines
BEND = 24                  # degrees; a street front that turns more sharply is two fronts


def polygons(shape, smallest=0.):
    return [p for p in shapely.get_parts(shape) if p.geom_type == "Polygon" and p.area > smallest]


def lines(shape):
    parts = [p for p in shapely.get_parts(shape) if p.geom_type == "LineString"]
    return list(shapely.get_parts(shapely.line_merge(shapely.MultiLineString(parts)))) if len(parts) > 1 else parts


# --- plots ----------------------------------------------------------------------------------
@dataclass
class Plot:
    shape: Polygon
    fronts: list = field(default_factory=list)     # its sides on a street, see fronts()
    kept: list = field(default_factory=list)       # (name, Polygon) of landmarks
    name: str = ""                                 # its id, once it has one

    @property
    def at(self):
        return tuple(round(v) for v in self.shape.representative_point().coords[0])

    @property
    def id(self):
        return self.name or id_of(*self.at)


def id_of(e, n):
    """Where it is: 1432w-880n is 1432 m west and 880 m north of the map's origin."""
    return f"{abs(e)}{'we'[e >= 0]}-{abs(n)}{'sn'[n >= 0]}"


def is_street(tags):
    """Motorways and elevated roads still being built are left out, like in the 3D city. Driveways,
    parking and footpaths cross land, they do not divide it."""
    kind = tags["highway"].removesuffix("_link")
    if kind == "motorway" or kind == "construction" and tags.get("bridge", "no") != "no":
        return False
    return kind not in ("footway", "path", "steps", "cycleway", "track") and (kind != "service" or "name" in tags)


class Streets:
    """The ground that streets take up."""

    def __init__(self, maps, project):
        bands = []
        for f in maps.load("roads"):
            tags, line = f["properties"], project(f)
            if not is_street(tags):
                continue
            if line.geom_type in ("Polygon", "MultiPolygon"):
                bands.append(line)
                continue
            _, base, widest = maps.ROADS[tags["highway"].removesuffix("_link")]
            bands.append(line.buffer(maps.road_width(tags, base, widest) / 2 + PAVEMENT, quad_segs=4))
        self.area, self.bands = shapely.union_all(bands), shapely.STRtree(bands)

    def near(self, shape):
        return shapely.union_all(self.bands.geometries[self.bands.query(shape, "dwithin", 2)]).buffer(1.6)


def is_island(shape):
    """In the middle of a roundabout or a junction, rather than a piece of town."""
    return shape.area < 4000 and 4 * math.pi * shape.area / shape.length ** 2 > .9 or shape.area < 900 and shape.buffer(-6).is_empty


def plots(maps, ground, streets, landmarks):
    """All plots of the region. landmarks: (name, footprint)."""
    taken = [streets.area, ground.inland.buffer(2)]
    taken += [line.buffer(TRACK) for lines in ground.rail.values() for line in lines]
    taken += [line.buffer(width / 2 + 2) for width, lines in ground.streams.items() for line in lines]
    taken += [ground.cover[kind].buffer(.5) for kind in GREEN if kind in ground.cover]
    free = shapely.difference(ground.land.buffer(-2), shapely.union_all(taken), grid_size=GRID)
    half = NARROW / 2
    found = []
    for piece in polygons(free, SMALLEST):
        wide = piece.buffer(-half, join_style="mitre", mitre_limit=3).buffer(half, join_style="mitre", mitre_limit=3)
        found += [Plot(orient(p)) for p in polygons(shapely.intersection(wide, piece, grid_size=GRID).simplify(.8), SMALLEST) if not is_island(p)]
    for p in found:
        p.fronts = fronts(p.shape, streets.near(p.shape))
    tree = shapely.STRtree([p.shape for p in found])
    for name, footprint in landmarks:
        for i in tree.query(footprint, "intersects"):
            p = found[i]
            if footprint.intersection(p.shape).area > .1 * footprint.area:
                yard = footprint.minimum_rotated_rectangle.buffer(AROUND, join_style="mitre").intersection(p.shape)
                p.kept += [(name, orient(y)) for y in polygons(yard, 20)]
    return sorted(found, key=lambda p: p.at)


# --- parcels ------------------------------------------------------------------------------------
def fronts(shape, near):
    """The sides of a plot that lie on a street, as lines without sharp corners, longest first.
    The plot is on their left. near: the ground that is street or right beside it."""
    chains = []
    for ring in (shape.exterior, *shape.interiors):
        points = list(ring.coords)[:-1]
        turn = []
        for i, p in enumerate(points):
            a, b = points[i - 1], points[(i + 1) % len(points)]
            d = math.atan2(b[1] - p[1], b[0] - p[0]) - math.atan2(p[1] - a[1], p[0] - a[0])
            turn.append(abs(math.degrees((d + math.pi) % (2 * math.pi) - math.pi)))
        sharp = [i for i, t in enumerate(turn) if t > BEND] or [0]
        for a, b in zip(sharp, sharp[1:] + [sharp[0] + len(points)]):
            line = LineString([points[i % len(points)] for i in range(a, b + 1)])
            chains += [part for part in lines(line.intersection(near)) if part.length > 4]
    return sorted(chains, key=lambda c: -c.length)


def along(line, at):
    """The point `at` metres along a line, and the direction to its left, smoothed over a few metres."""
    a, b = line.interpolate(max(0, at - 4)), line.interpolate(min(line.length, at + 4))
    size = math.hypot(b.x - a.x, b.y - a.y) or 1
    p = line.interpolate(at)
    return np.array([p.x, p.y]), np.array([-(b.y - a.y) / size, (b.x - a.x) / size])


def depth_at(shape, streets, point, inward, deep):
    """How deep a parcel may be here: to the back of the parcels on the next street, or right through."""
    ray = LineString([point + inward * .5, point + inward * deep * 3]).intersection(shape)
    first = min(shapely.get_parts(ray), key=lambda g: g.distance(Point(point)), default=None)
    through = (first.length if first is not None and first.geom_type == "LineString" else 0) + .5
    if through < 1.45 * deep:
        return through
    shared = Point(point + inward * through).distance(streets) < 1
    return through / 2 if shared and through < 2.6 * deep else deep


def cut(plot, front, deep, seed):
    """Parcels about `front` metres wide and `deep` metres deep along the streets. What is left in the
    middle of a large plot stays undivided."""
    dice = random.Random(f"{plot.id} {seed}")
    rest = plot.shape.difference(shapely.union_all([k for _, k in plot.kept]).buffer(.01)) if plot.kept else plot.shape
    smallest, made = .4 * front * min(deep, 1.5 * front), []
    whole, streets = rest, shapely.union_all(plot.fronts)
    for chain in plot.fronts:
        for free in lines(chain.intersection(rest.boundary.buffer(.3))):
            if free.length < .55 * front:
                continue
            count = max(1, round(free.length / front))
            widths = np.array([dice.uniform(.85, 1.15) for _ in range(count)])
            stops = np.concatenate([[0], np.cumsum(widths)]) * free.length / widths.sum()
            sides = [along(free, s) for s in stops]
            depths = [depth_at(whole, streets, p, n, deep) for p, n in sides]
            middles = [depth_at(whole, streets, *along(free, (a + b) / 2), deep) for a, b in zip(stops, stops[1:])]
            for i in range(count):
                (p, n), (q, m) = sides[i], sides[i + 1]
                # Straight across its own middle, so that a dent in the back does not skew the parcel.
                d = float(np.median([depths[i], middles[i], depths[i + 1]]))
                outline = Polygon([p - n * 2, q - m * 2, q + m * d, p + n * d])
                if not outline.is_valid:
                    continue
                pieces = polygons(outline.intersection(rest), 1)
                if pieces:
                    rest = rest.difference(shapely.union_all(pieces).buffer(.01))      # inside a bend, the next one would overlap it
                    made += [(g, free) for g in pieces]
    return tidy(made, whole, rest, front, deep, smallest)


def tidy(made, whole, rest, front, deep, smallest):
    """Joins scraps to the neighbour they share most with, and starts every outline at its front."""
    shapes, sides = [g for g, _ in made], [s for _, s in made]
    scraps = [g for g in polygons(rest, .5) if g.area < 1.1 * front * deep and g.buffer(-front / 2).is_empty or g.area < smallest]
    street = lambda i: shapes[i].exterior.intersection(sides[i].buffer(.4)).length
    poor = {i for i, g in enumerate(shapes) if g.area < smallest or street(i) < .45 * front}
    queue = [(shapes[i], i) for i in sorted(poor, key=lambda i: shapes[i].area)] + [(g, None) for g in scraps]
    for g, i in queue:
        best, share = None, 1.
        wide = g.buffer(.15)
        for k, other in enumerate(shapes):
            if k in poor or not wide.intersects(other):
                continue
            common = other.exterior.intersection(wide).length
            if common > share:
                best, share = k, common
        if best is not None:
            joined = shapes[best].union(g.buffer(.06)).buffer(.1, join_style="mitre").buffer(-.1, join_style="mitre")
            if joined.geom_type == "Polygon" and not joined.interiors and joined.area > .8 * joined.minimum_rotated_rectangle.area * (.75 if shapes[best].area < joined.area * .7 else .8):
                shapes[best] = joined
    out = []
    for i, g in enumerate(shapes):
        if i not in poor:
            inside = max(polygons(g.simplify(.25).intersection(whole)), key=lambda p: p.area)
            out.append(start_at_front(Polygon(inside.exterior), sides[i]))
    return out


def start_at_front(shape, side):
    points = list(orient(shape).exterior.coords)[:-1]
    near = side.buffer(.5)
    length = [LineString([p, points[(i + 1) % len(points)]]).intersection(near).length for i, p in enumerate(points)]
    i = max(range(len(points)), key=length.__getitem__)
    return Polygon(points[i:] + points[:i])

"""Turns the footprints on today's map into plots for a colonial city.

The map shows modern Colombo, and says little about most buildings. So:

- Nothing stands on a road or a railway. A footprint that does is cut back, or left out if too little remains.
- Roofs over railway tracks become platform roofs on iron columns. Roofs over roads are left out.
- Buildings beside the railway and the harbour become goods sheds, long ones a row of them.
- Long blocks that nothing is known about become rows of shophouses, back to back if they are deep.
- Tower blocks become grand hotels and offices of three to five floors.

Everything here is in metres east and north of the region's middle.
"""
from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass, field

import shapely
from shapely.geometry import Point, Polygon, box

PAVEMENT = {"service": -.3, "foot": None, "construction": None}            # metres beside the carriageway that stay free; None: may be built over
TRACK = 1.9                # metres from the middle of a track to the nearest wall
TALL = 6, 25               # floors or metres; more than this is a tower block
FORT = box(-1990, -260, -860, 1100)                                        # offices and hotels rather than shops
HARBOUR = box(-1700, 820, 900, 2200)                                       # the sea in here is the harbour
KNOWN = {"name", "amenity", "office", "government", "tourism", "historic", "religion", "shop"}
PUBLIC = {"civic", "public", "government", "hotel", "office", "train_station", "church", "mosque", "temple", "school", "hospital"}


@dataclass
class Plot:
    """One building to make. `facing`: the direction its front looks, if that is not simply the nearest street."""
    name: str
    shape: Polygon
    kind: str | None = None                               # type of the recipe; None: the generator's own guess
    facing: tuple | None = None
    more: dict = field(default_factory=dict)              # other settings of the recipe

    @property
    def floors(self):
        """Roughly, as long as the generator has not decided."""
        return self.more.get("height", {}).get("floors") or (4 if self.kind == "grand" else 2)


def polygons(shape, smallest):
    return [p for p in shapely.get_parts(shape) if p.geom_type == "Polygon" and p.area > smallest]


def rectangle(shape):
    """(long side, short side, direction of the long side, share of the rectangle that is filled)."""
    corners = list(shape.minimum_rotated_rectangle.exterior.coords)
    sides = sorted(((math.dist(a, b), a, b) for a, b in zip(corners[:2], corners[1:3])), key=lambda s: s[0])
    (short, *_), (long, a, b) = sides
    return long, short, ((b[0] - a[0]) / long, (b[1] - a[1]) / long), shape.area / max(1, long * short)


class Plots:
    def __init__(self, ground, drawing):
        """ground, drawing: a Ground of generate-map.py, and the Drawing of it that the city shows."""
        bands, self.middles = [], []
        for groups in drawing.roads.values():
            for (_, group, width, _), lines in groups:
                beside = PAVEMENT.get(group, .9)
                if beside is not None:
                    bands += list(shapely.buffer(lines.tree.geometries, width / 2 + beside, cap_style="flat"))
                if group not in ("foot", "service", "construction"):
                    self.middles += list(lines.tree.geometries)
        tracks = [line for lines in ground.rail.values() for line in lines]
        self.roads, self.rails = shapely.STRtree(bands), shapely.STRtree(shapely.buffer(tracks, TRACK, cap_style="flat"))
        self.middles = shapely.STRtree(self.middles)
        self.harbour = ground.sea.intersection(HARBOUR)
        self.out, self.left_out, self.cut = [], [], 0

    @staticmethod
    def on(tree, shape):
        """The part of `shape` that is taken by these roads or rails."""
        return shapely.union_all([tree.geometries[i] for i in tree.query(shape, "intersects")]).intersection(shape)

    def add(self, name, shape, tags, floors, tall):
        """Work out what stands on one footprint. floors, tall: from the map, or 0."""
        over_rails, over_roads = self.on(self.rails, shape), self.on(self.roads, shape)
        platform = tags.get("railway") in ("station", "platform") or tags.get("public_transport") in ("station", "platform")
        if over_roads.area > .1 * shape.area:
            platform = False
            if tags.get("building") == "roof":
                self.left_out.append((name, "a roof over a road"))
                return
        if rectangle(shape)[3] < .7 and over_rails.is_empty:      # a platform roof is a rectangle, this is not
            platform = False
        if platform or tags.get("building") == "roof" or over_rails.area > max(12, .06 * shape.area):
            self.canopy(name, shape)
            return
        for k, piece in enumerate(self.clear(name, shape, over_rails, over_roads)):
            self.one(name if k == 0 else f"{name}-{'abcdefgh'[k % 8]}", piece, tags, floors, tall)

    def clear(self, name, shape, *taken):
        taken = shapely.union_all(taken)
        if taken.area < max(1.5, .006 * shape.area):
            return [shape]
        self.cut += 1
        rest = shape.difference(taken.buffer(.05)).buffer(-1.6, join_style="mitre").buffer(1.6, join_style="mitre").simplify(.35)
        pieces = sorted(polygons(rest, 40), key=lambda p: -p.area)
        if not pieces or pieces[0].area < min(.3 * shape.area, 300):
            self.left_out.append((name, "on a road or a railway"))
            return []
        return pieces

    def one(self, name, shape, tags, floors, tall):
        dice, known = random.Random(name), KNOWN & set(tags) or tags.get("building") in PUBLIC
        long, short, along, filled = rectangle(shape)
        in_fort = FORT.contains(shape.centroid)
        near_rails = len(self.rails.query(shape, "dwithin", 11)) > 0
        at_harbour = shape.distance(self.harbour) < 210 and shape.area > 420 and not in_fort
        if floors > TALL[0] or tall > TALL[1]:
            self.out.append(Plot(name, shape, "grand", more={"height": {"floors": dice.choice([4, 5, 5]) if max(floors, tall / 3.5) > 14 else dice.choice([3, 4, 4])}}))
        elif tags.get("building") in ("industrial", "warehouse") or not known and shape.area > 110 and (near_rails or at_harbour):
            self.sheds(name, shape, dice)
        elif not known and not in_fort and long > 15 and short > 6.5 and filled > .78 and short < 48:
            self.terrace(name, shape, dice, floors)
        elif not known and in_fort and shape.area > 380:
            self.out.append(Plot(name, shape, dice.choice(["grand", "grand", "civic"]) if short > 11 else None, more={"height": {"floors": int(min(5, floors))}} if floors > 1 else {}))
        else:
            more = {"height": {"floors": int(max(1, min(5, floors)))}} if floors else {}
            if tall > 4:
                more.setdefault("height", {})["walls"] = round(min(30, tall * .8), 1)         # the map's height includes the roof
            if not known:                                 # large, but nothing says it is grand
                more |= {"tower": "none", "portico": {"columns": 0}}
            self.out.append(Plot(name, shape, "civic" if long > 45 else None, more=more))

    def canopy(self, name, shape):
        shape = shape.minimum_rotated_rectangle
        long, short, along, _ = rectangle(shape)
        if short > 2.5 and shape.area > 30:
            self.out.append(Plot(name, shape, "canopy", (along[1], -along[0])))

    def rows(self, shape, along, deepest):
        """Cut a deep block lengthwise. Yields (piece, the direction it faces), with street fronts where there are streets."""
        side = (along[1], -along[0])
        long, short, _, _ = rectangle(shape)
        x, y = shape.centroid.coords[0]
        street = lambda s: min([Point(x + s * side[0] * short / 2, y + s * side[1] * short / 2).distance(self.middles.geometries[i]) for i in self.middles.query_nearest(Point(x + s * side[0] * short / 2, y + s * side[1] * short / 2))] or [0])
        best = 1 if street(1) <= street(-1) else -1
        if short <= deepest:
            yield shape, (best * side[0], best * side[1])
            return
        for s in (1, -1):                                 # two rows, back to back
            half = Polygon([(x + along[0] * a * long + side[0] * b * s * short, y + along[1] * a * long + side[1] * b * s * short) for a, b in ((-1, 0), (1, 0), (1, 1), (-1, 1))])
            for piece in polygons(shape.intersection(half), 30):
                yield piece, (s * side[0], s * side[1])

    @staticmethod
    def slices(shape, along, widths):
        """Cut across its length, into pieces as wide as `widths`."""
        angle = math.atan2(along[1], along[0])
        level = shapely.affinity.rotate(shape, -angle, origin=(0, 0), use_radians=True)
        x0, y0, x1, y1 = level.bounds
        scale, x = (x1 - x0) / sum(widths), x0
        for w in widths:
            for piece in polygons(level.intersection(box(x, y0 - 1, x + w * scale, y1 + 1)), 25):
                yield shapely.affinity.rotate(piece, angle, origin=(0, 0), use_radians=True)
            x += w * scale

    def sheds(self, name, shape, dice):
        long, short, along, filled = rectangle(shape)
        if filled < .7 or long < 26:
            self.out.append(Plot(name, shape, "warehouse", None if short > 17 else (along[1], -along[0])))
            return
        look = {k: dice.randrange(10 ** 5) for k in ("seed",)}                       # one owner, one look
        number = 0
        for row, facing in self.rows(shape, along, 46):
            deep = rectangle(row)[1]
            count = max(1, round(long / (14 if deep > 19 else 30)))
            for piece in self.slices(row, along, [1] * count):
                self.out.append(Plot(f"{name}-{number}", piece, "warehouse", facing, dict(look)))
                number += 1

    def terrace(self, name, shape, dice, floors):
        long, short, along, _ = rectangle(shape)
        number = 0
        for row, facing in self.rows(shape, along, 25):
            widths = [dice.uniform(6.4, 9.6) for _ in range(max(1, round(long / 8.2)))]
            for piece in self.slices(row, along, widths):
                more = {"height": {"floors": max(1, min(4, int(floors) - dice.choice([0, 0, 1])))}} if floors else {}
                self.out.append(Plot(f"{name}-{number}", piece, "shophouse", facing, more))
                number += 1

    def finish(self):
        """Where two footprints cover the same ground, keep the platform roof, or else the larger one."""
        order = sorted(range(len(self.out)), key=lambda i: (self.out[i].kind != "canopy", -self.out[i].shape.area))
        rank, all_shapes, gone = {i: k for k, i in enumerate(order)}, shapely.STRtree([p.shape for p in self.out]), set()
        for i in order:
            shape = self.out[i].shape
            if any(rank[k] < rank[i] and k not in gone and shape.intersection(self.out[k].shape).area > .15 * shape.area for k in all_shapes.query(shape)):
                gone.add(i)
                self.left_out.append((self.out[i].name, "where another building stands"))
        self.out = [p for i, p in enumerate(self.out) if i not in gone]


def recipe(plot, tags, near, layouts, to_utm):
    """A recipe for the generator. near: the shapes that may touch it. to_utm: moves a shape to where `layouts` wants it."""
    area, front = to_utm(plot.shape), None
    points = layouts.tidy(list(area.exterior.coords))
    if plot.facing:
        def cost(i):
            a, b = points[i], points[(i + 1) % len(points)]
            long = math.dist(a, b)
            return -((b[1] - a[1]) * plot.facing[0] - (b[0] - a[0]) * plot.facing[1]) / max(long, .01) * min(long, 4)
        front = min(range(len(points)), key=cost)
    plan, place = layouts.plan_of(area, f"osm:{plot.name}", [to_utm(s) for s in near], front)
    if plot.kind == "canopy":
        plan.pop("courts", None)
        plan.pop("shared", None)
    seed = int(re.sub(r"\D", "", plot.name) or 1) % 100000
    return {"schemaVersion": 1, "name": layouts.slug(plot.name), "type": plot.kind or layouts.guess_type(area.area, tags), "seed": seed, "plan": plan, "place": place, **plot.more}

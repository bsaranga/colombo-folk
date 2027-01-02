"""Decides what the first buildings of the city are, and where they stand.

The land between the streets comes from land.py, the hotspots from the studio, and what is built
where from data/blocks.json. For each plot:

1. It becomes one kind of block, which its district and its surroundings make more or less likely.
2. It is cut into parcels: as the studio says, or else of the size that suits the block.
3. Each parcel starts with a building or stays empty, by the chance that the hotspots give there.
4. The building stands on its parcel with its front along the street, on a corner with two.

Everything depends on the plot and the parcel alone: a hotspot that grows adds buildings, and leaves
the others as they are. Everything is in metres east and north of the region's middle.
"""
from __future__ import annotations

import json
import math
import random
import sys
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import shapely
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "3d-experiments" / "generator")]

import land  # noqa: E402
import layouts  # noqa: E402
from recipe import choose, merge  # noqa: E402

HOTSPOTS, BLOCKS = ROOT / "data" / "hotspots.json", ROOT / "data" / "blocks.json"
HARDLY = .002                                             # a chance too small to cut up a plot for
NEAR = {"water": 130, "rails": 40, "main": 22}            # metres from a plot that count as near
TALLER = {"shophouse": 3, "civic": 3, "grand": 5}         # most floors, when the centre of a hotspot adds one


@dataclass
class Hotspot:
    at: tuple
    spread: float
    peak: float

    def share(self, e, n):
        """How much of the peak is left here. Same as Hotspot in web/Studio/Hotspots.cs."""
        return math.exp(-((e - self.at[0]) ** 2 + (n - self.at[1]) ** 2) / (2 * self.spread ** 2))


def read_hotspots(ground):
    """ground(lat, lon): metres from the region's middle."""
    return [Hotspot(ground(*h["at"]), h["spread"], h["peak"]) for h in json.loads(HOTSPOTS.read_text())] if HOTSPOTS.exists() else []


def chance(hotspots, e, n):
    """That a parcel here starts with a building. Hotspots that overlap each get their try."""
    return 1 - math.prod(1 - h.peak * h.share(e, n) for h in hotspots)


@dataclass
class Seed:
    """A building to make. `facing`: the direction its front looks."""
    name: str
    shape: Polygon
    facing: tuple
    recipe: dict                                          # settings for the generator, with its type
    kind: str = ""                                        # of block
    streets: list = field(default_factory=list)           # lines that a wall may front on

    @property
    def floors(self):
        """Roughly, as long as the generator has not decided."""
        return self.recipe.get("height", {}).get("floors") or 1


class Town:
    """What the rules want to know about the surroundings."""

    def __init__(self, hotspots, sea=(), rails=(), main=(), blocks=None):
        self.hotspots, self.blocks = hotspots, blocks or json.loads(BLOCKS.read_text())
        self.near = {"water": shapely.STRtree(list(sea)), "rails": shapely.STRtree(list(rails)), "main": shapely.STRtree(list(main))}

    def around(self, shape):
        """Which of the things that blocks like are here."""
        found = {what for what, tree in self.near.items() if len(tree.query(shape, "dwithin", NEAR[what]))}
        middle = shape.representative_point()
        return found | ({"centre"} if any(h.share(middle.x, middle.y) > math.exp(-.5) for h in self.hotspots) else set())

    def likeliest(self, shape):
        """No parcel of this plot can have a higher chance than this."""
        return 1 - math.prod(1 - h.peak * math.exp(-shape.distance(Point(h.at)) ** 2 / (2 * h.spread ** 2)) for h in self.hotspots)


def liked(weight, thing, around):
    return weight * math.prod(by for what, by in thing.get("likes", {}).items() if what in around)


def draw(dice, options):
    """One of [(weight, thing)]."""
    at = dice.random() * sum(w for w, _ in options)
    for weight, thing in options:
        at -= weight
        if at < 0:
            return thing
    return options[-1][1]


def kind_of(plot, shape, town, size=None):
    """The kind of block a plot becomes. size: of its parcels, if the studio has cut them already."""
    kinds = town.blocks["kinds"]
    weights = town.blocks["districts"].get(plot["district"]) or {}
    if not weights:
        return None
    around, room = town.around(shape), 2 * shapely.maximum_inscribed_circle(shape).length
    options = []
    for name, weight in weights.items():
        kind = kinds[name]
        front, depth = kind["parcel"]["front"], kind["parcel"]["depth"]
        if size:
            fits = .6 < size["front"] / front < 1.7
        else:
            fits = shape.area > 1.3 * front * depth and room > .6 * min(front, depth)
        if fits:
            options.append((liked(weight, kind, around), name))
    if not options:                                       # the nearest in size
        want = size["front"] if size else 0
        return min(weights, key=lambda name: abs(kinds[name]["parcel"]["front"] - want))
    return draw(random.Random(f"{plot['id']}:block"), options)


def parcels_of(plot, shape, kind):
    """[Polygon], each starting with its side on the street."""
    if plot["cut"]:
        return [Polygon(p) for p in plot["parcels"]]
    made = land.Plot(shape, [LineString(f) for f in plot["fronts"]], [(k["name"], Polygon(k["outline"])) for k in plot["kept"]], name=plot["id"])
    return land.cut(made, kind["parcel"]["front"], kind["parcel"]["depth"], 1)


def place(parcel, building, dice, row):
    """(the ground a building takes on its parcel, the direction it faces), or None if it does not fit.
    row: a number from 0 to 1 that its neighbours share, so that a street keeps its line."""
    a, b = parcel.exterior.coords[:2]
    angle = math.atan2(b[1] - a[1], b[0] - a[0])
    level = affinity.rotate(affinity.translate(parcel, -a[0], -a[1]), -angle, origin=(0, 0), use_radians=True)       # the street runs along y = 0, the land is above
    (least, most), (shallow, deepest) = building["wide"], building["deep"]
    x0, y0, x1, y1 = level.bounds
    y0 = max(y0, -1)
    if building["stands"] == "street":
        deep = min(shallow + (deepest - shallow) * row + dice.choice([0, 0, 0, -1.5, 2]), deepest, y1 - 1.5)
        if deep < shallow * .85:
            return None
        cut = level.intersection(box(x0 - 1, y0 - 5, x1 + 1, deep))
        pieces = land.polygons(cut.buffer(-1.2, join_style="mitre").buffer(1.2, join_style="mitre").simplify(.25), 12)
        if not pieces:
            return None
        shape = Polygon(layouts.tidy(list(max(pieces, key=lambda p: p.area).exterior.coords)))      # as the generator will build it
        if shape.difference(level.buffer(.15)).area > .4 or shape.area < .75 * shape.minimum_rotated_rectangle.area:
            shape = layouts.largest_box(cut, x0, y0, x1, deep, min(least, shallow) * .9)       # an odd corner gets a plain building
            if shape is None or shape.bounds[1] > 1.5:
                return None
        wide = shape.area / max(1, shape.bounds[3] - shape.bounds[1])
        if not least <= wide <= most:
            return None
    else:
        free = level.buffer(-1.5 if building["stands"] == "yard" else -3, join_style="mitre")
        wide, deep = dice.uniform(least, most), dice.uniform(shallow, deepest)
        back = 1.5 if building["stands"] == "yard" else max(5, min(16, (y1 - deep) * dice.uniform(.25, .45)))
        middle = Point((x0 + x1) / 2, 0).x
        shape = layouts.largest_box(free, middle - wide / 2, y0 + back, middle + wide / 2, y0 + back + deep, min(least, shallow) * .9)
        if shape is None:
            return None
        sx0, sy0, sx1, sy1 = shape.bounds
        if sx1 - sx0 < least * .95 or sy1 - sy0 < shallow * .9:
            return None
    shape = affinity.translate(affinity.rotate(shape, angle, origin=(0, 0), use_radians=True), *a)
    return shape, (math.sin(angle), -math.cos(angle))


def seed_plot(plot, town):
    """The first buildings of one plot."""
    shape = Polygon(plot["outline"][0], plot["outline"][1:])
    if not plot["fronts"] or town.likeliest(shape) < HARDLY:
        return []
    name = kind_of(plot, shape, town, plot["cut"] and {"front": plot["cut"][0], "depth": plot["cut"][1]})
    if name is None:
        return []
    kind, out, streets = town.blocks["kinds"][name], [], [LineString(f) for f in plot["fronts"]]
    centre, row = "centre" in town.around(shape), random.Random(f"{plot['id']}:row").random()
    for i, parcel in enumerate(parcels_of(plot, shape, kind)):
        own = f"{plot['id']}-{i}"
        corners = list(parcel.exterior.coords)[:-1]
        middle = [sum(c) / len(corners) for c in zip(*corners)]                     # as the studio reckons it
        if random.Random(f"{own}:starts").random() >= chance(town.hotspots, *middle):
            continue
        dice, here = random.Random(f"{own}:what"), town.around(parcel)
        options = [(liked(b["weight"], b, here), b) for b in kind["buildings"]]
        while options:
            building = draw(dice, options)
            placed = place(parcel, building, dice, row)
            if placed:
                break
            options = [o for o in options if o[1] is not building]
        else:
            continue
        recipe = choose(building["recipe"], zlib.crc32(own.encode()))
        if centre and recipe["type"] in TALLER and "floors" in recipe.get("height", {}) and dice.random() < .3:
            recipe["height"]["floors"] = min(recipe["height"]["floors"] + 1, TALLER[recipe["type"]])
        out.append(Seed(own, *placed, recipe, name, streets if building["stands"] == "street" else []))
    return out


def recipe_of(seed, touching, to_utm):
    """The complete recipe for the generator. touching: shapes that may share a wall with it.
    to_utm: moves a shape to where `layouts` wants it."""
    area = to_utm(seed.shape)
    points = layouts.tidy(list(area.exterior.coords))
    walls = [(points[i], points[(i + 1) % len(points)]) for i in range(len(points))]

    def turned_away(i):
        (ax, ay), (bx, by) = walls[i]
        long = math.hypot(bx - ax, by - ay)
        return -((by - ay) * seed.facing[0] - (bx - ax) * seed.facing[1]) / max(long, .01) * min(long, 4)
    front = min(range(len(points)), key=turned_away)
    plan, spot = layouts.plan_of(area, f"parcel:{seed.name}", [to_utm(s) for s in touching], front)
    if seed.streets:                                      # on a corner, the other side on a street is a front as well
        lines = to_utm(shapely.MultiLineString(seed.streets))
        also = [i for i, (a, b) in enumerate(walls) if i != front and math.dist(a, b) > 4 and all(lines.distance(LineString([a, b]).interpolate(t, normalized=True)) < 1 for t in (.2, .5, .8))]
        if also:
            plan["front"] = [front, *also]
            plan["shared"] = [i for i in plan.get("shared", []) if i not in also]
    return merge({"schemaVersion": 1, "name": seed.name, "seed": zlib.crc32(seed.name.encode()) % 100000, "plan": plan, "place": spot}, seed.recipe)


# --- models --------------------------------------------------------------------------------------
AHEAD = 400                                               # metres that a model looks out for the water


def site(plot, size, water, taken):
    """Where a model stands on this plot: (the ground it takes, its middle, the compass direction of its front), or None
    if there is no room. Its front lies along a street, and looks at the water, the nearer the better.
    size: how wide and how deep it is. water: one shape. taken: a tree of ground that is not free."""
    shape, (wide, deep), best = Polygon(plot["outline"][0], plot["outline"][1:]), size, None
    for (ax, ay), (bx, by) in (side for front in plot["fronts"] for side in zip(front[:-1], front[1:])):
        long = math.hypot(bx - ax, by - ay)
        if long < wide * .6:
            continue
        x, y = (bx - ax) / long, (by - ay) / long
        if not shape.buffer(.1).contains(Point((ax + bx) / 2 - y, (ay + by) / 2 + x)):
            x, y, ax, ay = -x, -y, bx, by                 # the land is on the left
        steps = max(1, round((long - wide * .6) / 5))
        for along in (wide * .3 + (long - wide * .6) * i / steps for i in range(steps + 1)):
            fx, fy = ax + x * along + y * -.3, ay + y * along + x * .3                                       # the middle of its front
            e, n = fx - y * deep / 2, fy + x * deep / 2
            ground = Polygon([(e + x * u - y * v, n + y * u + x * v) for u, v in ((-wide / 2, -deep / 2), (wide / 2, -deep / 2), (wide / 2, deep / 2), (-wide / 2, deep / 2))])
            if ground.difference(shape).area > .5 or len(taken.query(ground, "intersects")):
                continue
            ahead = LineString([(fx, fy), (fx + y * AHEAD, fy - x * AHEAD)]).intersection(water)
            score = (AHEAD if ahead.is_empty else ahead.distance(Point(fx, fy))) + ground.distance(water) / 2 + abs(along - long / 2) / 20
            if best is None or score < best[0]:
                best = score, ground, (e, n), math.degrees(math.atan2(y, -x)) % 360
    return best and best[1:]


# --- platform roofs ------------------------------------------------------------------------------
def platform_roofs(found, rails, roads):
    """The roofs at stations: the only buildings that are still where today's map has them, because the tracks are.
    found: {name: (shape, tags)}; rails, roads: trees of the ground they take."""
    on = lambda tree, shape: shapely.union_all(tree.geometries[tree.query(shape, "intersects")]).intersection(shape).area
    out = []
    for name, (shape, tags) in found.items():
        station = {tags.get("railway"), tags.get("public_transport")} & {"station", "platform"}
        if not (station or tags.get("building") == "roof") or not len(rails.query(shape, "dwithin", 3)) or on(roads, shape) > .1 * shape.area:
            continue
        whole = shape.minimum_rotated_rectangle
        (ax, ay), (bx, by), (cx, cy) = list(whole.exterior.coords)[:3]
        sides = sorted([(math.hypot(bx - ax, by - ay), bx - ax, by - ay), (math.hypot(cx - bx, cy - by), cx - bx, cy - by)])
        (short, *_), (long, x, y) = sides
        if short > 2.5 and shape.area > max(30, .7 * whole.area) and long < 400:
            out.append(Seed(name, whole, (y / long, -x / long), {"type": "canopy"}, "platform"))
    return out


def apart(seeds):
    """Without those that stand where another does. A roof over tracks goes first, then the larger."""
    order = sorted(seeds, key=lambda s: (s.kind != "platform", -s.shape.area))
    tree, gone = shapely.STRtree([s.shape for s in order]), set()
    for i, s in enumerate(order):
        if any(k < i and k not in gone and s.shape.intersection(order[k].shape).area > .02 * s.shape.area for k in tree.query(s.shape, "intersects")):
            gone.add(i)
    left = {id(order[i]) for i in gone}
    return [s for s in seeds if id(s) not in left]

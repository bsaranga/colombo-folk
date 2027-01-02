"""The lie of the land and what covers it: heights, and for every point how far it is from a street or the
water, how closely built it is, how green, and which plants grow there. generate-city.py writes it to files.

Everything follows from what stands in the city. Where buildings crowd together, streets are cobbled and
the ground is bare; where there are few, they are narrow dirt tracks between trees. docs/terrain.md explains it.

Coordinates are metres east and north of the map origin. Grids have their south-west corner first.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import shapely
import shapely.ops
from PIL import Image, ImageDraw
from scipy import ndimage

import waters

ROOT = Path(__file__).resolve().parent.parent
RELIEF = ROOT / "data" / "region" / "relief.png"
RELIEF_STEP = 50

RISE = 1.7                 # hills are this many times as high as the real ones, which are easy to miss
LOWEST = 1.1               # dry land, in metres above the water
SHORE, BANK = 70, .13      # land rises to its full height over this many metres from the sea or a lake, and nowhere steeper than this from any water
HALF, STEP = 6000, 25      # the city: from -HALF to HALF in both directions, a height every STEP metres
CELL = 4                   # metres, of the maps of the whole city
SPREAD = 70                # metres, over which buildings make a neighbourhood
VILLAGE, TOWN = .05, .17   # share of the ground that is built on: below the first all is green, above the second all is paved

SQUARE, FRAME = 1000, 1024                                # a square of ground, and the larger square its pictures show
ROAD_REACH, WATER_REACH = 12.7, 31                        # metres to either side of an edge that the pictures tell
MEADOW, GROVE = .2, .74     # of the fields outside the town, the share that is open grass, and where coconuts in rows begin
TRACK = {"trunk": .8, "primary": .8, "secondary": .75, "tertiary": .7, "local": .6, "service": .55, "construction": .7}     # width of a dirt road, as a share of today's

PLANTS = ("palm", "rain-tree", "mango", "slender-tree", "banana", "bush", "shrub", "fern", "broad-leaf", "tall-grass")
TREES = PLANTS[:5]
ROOM = {"palm": 1.6, "rain-tree": 5.5, "mango": 3.5, "slender-tree": 2.6, "banana": 1.5, "bush": 1.3, "shrub": .9, "fern": .8, "broad-leaf": .7, "tall-grass": .6}        # metres from a wall


def smooth(low, high, x):
    t = np.clip((x - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def draw(shapes, size, cell, west, south, values=None):
    """A picture of these polygons, `cell` metres to the pixel: 1, or its value, where one is."""
    image = Image.new("L" if values is None else "F", (size, size), 0)
    pen = ImageDraw.Draw(image)
    place = lambda ring: [((x - west) / cell, (y - south) / cell) for x, y in np.asarray(ring.coords)[:, :2]]
    for i, shape in enumerate(shapes):
        for part in shapely.get_parts(shape):
            if part.geom_type == "Polygon" and not part.is_empty:
                pen.polygon(place(part.exterior), fill=1 if values is None else float(values[i]))
                for hole in part.interiors:
                    pen.polygon(place(hole), fill=0)
    return np.asarray(image)


def signed(inside, cell):
    """Metres to the edge, above 0 inside."""
    if inside.all() or not inside.any():
        return np.full(inside.shape, 1e3 if inside.all() else -1e3, np.float32)
    far = ndimage.distance_transform_edt(inside) - ndimage.distance_transform_edt(~inside)
    return ((far - np.sign(far) * .5) * cell).astype(np.float32)


def noise(seed, size, cell, metres):
    """Soft blotches of about this many metres, from 0 to 1, each value as common as any other."""
    few = np.random.default_rng(seed).normal(size=(max(8, int(size * cell / metres * 2)),) * 2)
    wide = ndimage.zoom(few, size / len(few), order=3, mode="grid-wrap", grid_mode=True)[:size, :size]
    return ndimage.zoom(np.argsort(np.argsort(wide[::4, ::4].ravel())).reshape(wide[::4, ::4].shape) / wide[::4, ::4].size, 4, order=1)[:size, :size].astype(np.float32)


@dataclass
class Grid:
    """Values at points that are `step` metres apart."""
    west: float
    south: float
    step: float
    values: np.ndarray

    def at(self, points):
        """Between the points, flat triangles: the same as the browser draws. Their long side runs to the north-east."""
        points = np.asarray(points, float).reshape(-1, 2)
        x = np.clip((points[:, 0] - self.west) / self.step, 0, self.values.shape[1] - 1.0001)
        y = np.clip((points[:, 1] - self.south) / self.step, 0, self.values.shape[0] - 1.0001)
        i, j = x.astype(int), y.astype(int)
        u, v, z = x - i, y - j, self.values
        here, across = z[j, i], z[j + 1, i + 1]
        return np.where(u >= v, here + (z[j, i + 1] - here) * u + (across - z[j, i + 1]) * v, here + (across - z[j + 1, i]) * u + (z[j + 1, i] - here) * v)


@dataclass
class Terrain:
    surface: object                                       # the Ground of generate-map.py
    region: object
    walls: list                                           # outlines of the buildings
    pads: list                                            # outlines of landmarks, which need level ground
    plots: list = field(default_factory=list)             # [(outline, district)]

    def __post_init__(self):
        self.count = 2 * HALF // CELL
        wide = np.arange(-HALF + CELL / 2, HALF, CELL)
        self.middles = np.meshgrid(wide, wide)
        raw = np.asarray(Image.open(RELIEF), float)[::-1] / 100
        self.raw = Grid(-(len(raw) - 1) / 2 * RELIEF_STEP, -(len(raw) - 1) / 2 * RELIEF_STEP, RELIEF_STEP, raw)
        self.files = {}
        self._survey()
        self._heights()
        self._cover()

    def real(self, e, n):
        """The height of the real ground."""
        return self.raw.at(np.column_stack([np.ravel(e), np.ravel(n)])).reshape(np.shape(e))

    def share(self, folder):
        """Moves the large maps to files, so that several processes can read the same ones."""
        for name, value in list(vars(self).items()):
            if isinstance(value, np.ndarray) and value.nbytes > 1e6:
                self.files[name] = str(Path(folder) / f"{name}.npy")
                np.save(self.files[name], value.astype(np.float32))
        del self.middles
        self._open()

    def _open(self):
        for name, file in self.files.items():
            setattr(self, name, np.load(file, mmap_mode="r"))

    def __getstate__(self):
        return {k: v for k, v in vars(self).items() if k not in self.files}

    def __setstate__(self, state):
        vars(self).update(state)
        self._open()

    def _map(self, shapes):
        return draw(shapes, self.count, CELL, -HALF, -HALF)

    def _survey(self):
        """Where the water is and where buildings stand close together."""
        s, (e, n) = self.surface, self.middles
        self.inside = self._map([self.region]) > 0
        streams = [line.buffer(width / 2 + CELL / 2) for width, lines in s.streams.items() for line in lines]
        rim = self.region.boundary.intersection(s.sea.buffer(1)).buffer(6)                                # no strip of land where the map ends at sea
        self.wet = [s.sea, rim, *shapely.get_parts(s.inland), *(line.buffer(width / 2) for width, lines in s.streams.items() for line in lines)]
        self.sea = self._map([s.sea, rim]) > 0
        self.sea |= ~self.inside & (ndimage.gaussian_filter(self.real(e, n), 3) < .4) & (e < 1500)        # only so that the water near the edge of the region has the right depth
        self.open_sea = (self.sea & ~self.inside).astype(np.float32)
        self.water = signed(self.sea | (self._map([s.inland, *streams]) > 0), CELL)
        self.from_sea = -signed(self.sea, CELL)
        self.river = self._map([s.river]) > 0
        self.broad = signed(self.sea | (self._map([p for p in shapely.get_parts(s.inland) if p.area > 40000]) > 0), CELL)
        built = draw(self.walls + self.pads, self.count * 2, CELL / 2, -HALF, -HALF).reshape(self.count, 2, self.count, 2).mean((1, 3))
        self.near_wall = signed(built > .25, CELL)
        self.built = ndimage.gaussian_filter(built, SPREAD / CELL)
        land = ndimage.gaussian_filter((self.water < 0).astype(float), SPREAD / CELL)
        self.built = self.built / np.maximum(land, .35)                                                   # a quay is not less of a town for the water beside it
        self.paved = smooth(VILLAGE, TOWN, self.built)

    def _heights(self):
        line = np.arange(-HALF, HALF + 1, STEP)
        e, n = np.meshgrid(line, line)
        wet = self.sample(self.water, e, n)
        full = np.maximum(self.real(e, n) * RISE, LOWEST)
        rails = signed(self._map([l.buffer(3) for lines in self.surface.rail.values() for l in lines]) > 0, CELL)
        level = ndimage.gaussian_filter(full, 150 / STEP)
        full += (level - full) * smooth(-90, -20, self.sample(rails, e, n))                               # railways do not go up and down
        bank = LOWEST + BANK * np.maximum(-wet, 0)
        up = (full ** -4. + bank ** -4.) ** -.25                                                          # the lower of the two, without a crease
        up = np.maximum(up * smooth(0, SHORE, -self.sample(self.broad, e, n)), LOWEST * smooth(0, 14, -wet))
        up[wet >= 0] = 0
        self.levels = []                                                                                  # of the pads, in metres
        for pad in self.pads:
            x0, y0, x1, y1 = pad.bounds
            near = (e > x0 - 130) & (e < x1 + 130) & (n > y0 - 130) & (n < y1 + 130)
            far = shapely.distance(shapely.points(e[near], n[near]), pad)
            dry = (far < STEP) & (wet[near] < 0)
            level = max(LOWEST + .5, float(up[near][dry].mean()))
            if (wet[near][far < STEP] >= 0).any():
                level = min(level, LOWEST + 1.1)                                                          # at the water's edge
            self.levels.append(level)
            held = smooth(110, STEP * 1.5, far)
            up[near] = np.where(wet[near] >= 0, 0, up[near] + (level - up[near]) * held)
        self.height = Grid(-HALF, -HALF, STEP, up)
        edges = [self.height.at(shapely.get_coordinates(shapely.segmentize(pad, 10))) for pad in self.pads]
        self.terraces = [(pad, level, level - edge.min()) for pad, level, edge in zip(self.pads, self.levels, edges) if level - edge.min() > .1]      # those that reach out over the water

    def sample(self, field, e, n):
        """A map of the whole city at these points."""
        where = [(np.asarray(n, float) + HALF) / CELL - .5, (np.asarray(e, float) + HALF) / CELL - .5]
        return ndimage.map_coordinates(np.asarray(field, np.float32), where, order=1, mode="nearest")

    def _cover(self):
        """Green, sand, and how many trees and bushes to the hectare."""
        cover = {kind: self._map([shape]) > 0 for kind, shape in self.surface.cover.items()}
        none = np.zeros_like(self.inside)
        get = lambda *kinds: np.logical_or.reduce([cover.get(k, none) for k in kinds])
        soft = lambda mask, cells=1.5: ndimage.gaussian_filter(mask.astype(np.float32), cells)
        land, wild = self.water < 0, 1 - self.paved
        clumps, patches = noise(11, self.count, CELL, 150), noise(12, self.count, CELL, 45)
        fields = noise(13, self.count, CELL, 330)                                                         # below MEADOW open grass, above GROVE coconuts in rows
        works = soft(get("paved", "bare") & self.inside, 6) * wild                                        # quays and yards, now and then
        green = wild * (.62 + .38 * patches) * (1 - .8 * works)
        green *= 1 - .75 * smooth(-7, 0, self.near_wall)                                                  # trodden around the house
        ways = [line.buffer(width / 2) for groups in self.surface.roads.values() for (_, group, width, _), lines in groups.items() if group in TRACK for line in lines]
        yard = smooth(6, 14, -signed(self._map(ways) > 0, CELL)) * smooth(2, 8, -self.near_wall) * self.paved * (1 - np.minimum(1, soft(get("paved", "bare", "stone"), 3) * 1.5))
        green = np.maximum(green, yard * (.55 + .5 * patches))                                            # gardens behind the houses of the town
        green = np.maximum(green, .62 * soft(get("park", "pitch")))
        green = np.maximum(green, soft(get("wood", "wetland")) * .95)
        beach = self.surface.cover.get("sand")
        sand = soft(get("sand"), 1)
        coast = smooth(-16, -3, -self.from_sea) * (self.sample(self.paved, *self.middles) < .5) * (1 - np.minimum(1, works * 2)) * self.inside
        self.sand = np.clip(np.maximum(sand, coast * (1 - soft(get("stone")))), 0, 1)
        meadow, grove = smooth(MEADOW + .05, MEADOW - .05, fields), smooth(GROVE - .03, GROVE + .03, fields)
        trees = wild * 130 * (.2 + 1.55 * clumps ** 1.5) * (1 - .88 * meadow) * (1 - .9 * grove) + self.paved * 5 + yard * 55
        trees *= 1 - .93 * np.minimum(1, works * 1.4)
        trees = np.where(soft(get("park")) > .5, 34, trees)
        trees = np.where(soft(get("pitch")) > .3, 0, trees)
        trees = np.where(soft(get("wetland")) > .5, 45, trees)
        trees = np.where(soft(get("wood")) > .5, 230, trees)
        trees = np.where(self.sand > .5, 30 * wild, trees)
        self.trees = trees * land
        self.bushes = ((wild * (1 - .55 * grove) * (1 + .4 * meadow) * 420 + yard * 130) * (.3 + 1.4 * patches) * (1 - .9 * np.minimum(1, works * 1.4)) + soft(get("wetland", "wood")) * 260) * land * (soft(get("pitch", "park")) < .3) * (self.sand < .4)
        self.groves = grove * wild * (1 - np.minimum(1, works * 1.4)) * land * (self.sand < .4) * (soft(get("park", "pitch", "wood", "wetland")) < .2)
        crowns = smooth(60, 190, ndimage.gaussian_filter(self.trees, 3))
        self.green = np.clip(green + crowns * .5 * (green > .3), 0, 1) * (1 - self.sand)
        self.clumps, self.patches = clumps, patches

    def stand(self, outline, fronts):
        """(height of a building's floor, how far its foundation has to reach down), for an outline with these walls in front."""
        points = np.asarray(outline, float)
        after = np.roll(points, -1, 0)
        steps = [points[i] + (after[i] - points[i]) * s for i in fronts for s in (.15, .5, .85)]
        around = self.height.at(np.vstack([points, (points + after) / 2]))
        floor = max(self.height.at(steps).max(), around.mean()) + .05
        return float(floor), float(floor - around.min() + .5)

    # --- streets ------------------------------------------------------------------------------
    def streets(self):
        """[(from, to, width, kind of road, how paved)] of short pieces, narrower where nothing is paved."""
        out = []
        for groups in self.surface.roads.values():
            for (_, group, width, _), lines in groups.items():
                lines = [part for line in lines for part in shapely.get_parts(line) if part.geom_type == "LineString" and part.length > 1]
                for line in lines:
                    share = TRACK.get(group)
                    steps = max(1, round(line.length / (30 if share else 6)))
                    points = shapely.get_coordinates(line.simplify(.3))
                    cuts = shapely.line_interpolate_point(line, np.linspace(0, line.length, steps + 1))
                    marks = np.unique(np.concatenate([shapely.line_locate_point(line, shapely.points(points)), shapely.line_locate_point(line, cuts)]).round(2))
                    at = shapely.get_coordinates(shapely.line_interpolate_point(line, marks))
                    middle = (at[1:] + at[:-1]) / 2
                    paved = self.sample(self.paved, middle[:, 0], middle[:, 1])
                    dry = np.full(len(middle), True) if share else self.sample(self.water, middle[:, 0], middle[:, 1]) < 1      # footpaths have no bridges
                    wide = np.full(len(middle), 1.8) if share is None else width * (share + (1 - share) * paved)
                    out += [(a, b, w, group, p) for a, b, w, p, d in zip(at[:-1], at[1:], wide, paved, dry) if d]
        return out

    def plazas(self):
        return list(shapely.get_parts(self.surface.plazas)) if not isinstance(self.surface.plazas, list) else self.surface.plazas


def paint_streets(pieces, size, cell, west, south):
    """Metres to the edge of the nearest street, above 0 on it. Far from any it is only said to be far."""
    out, reach = np.full((size, size), -1e3, np.float32), ROAD_REACH + 2
    for a, b, wide, *_ in pieces:
        low, high = np.minimum(a, b) - wide / 2 - reach, np.maximum(a, b) + wide / 2 + reach
        i0, j0 = np.maximum(((low - (west, south)) / cell).astype(int), 0)
        i1, j1 = np.minimum(((high - (west, south)) / cell).astype(int) + 1, size)
        if i0 >= i1 or j0 >= j1:
            continue
        x, y = west + (np.arange(i0, i1) + .5) * cell - a[0], (south + (np.arange(j0, j1) + .5) * cell - a[1])[:, None]
        along = b - a
        t = np.clip((x * along[0] + y * along[1]) / max(along @ along, 1e-9), 0, 1)
        part = out[j0:j1, i0:i1]
        np.maximum(part, wide / 2 - np.hypot(x - t * along[0], y - t * along[1]), out=part)
    return out


def closed(far, gap):
    """Fills gaps narrower than this between two roadways: one broad street instead of two lanes."""
    wider = signed(far > -gap / 2, 1)                     # in pixels, as `far` is
    return np.maximum(far, np.minimum(wider - gap / 2 - 1, far + gap))


def picture(metres, reach):
    """Distances as grey: 128 is the edge."""
    return Image.fromarray(np.clip(128 + metres / reach * 127, 0, 255).round().astype(np.uint8)[::-1])


@dataclass
class Painter:
    """Draws the squares. Made once in every process, since it holds all streets and buildings."""
    terrain: Terrain

    def __post_init__(self):
        t = self.terrain
        self.pieces, self.plazas = t.streets(), [p for p in t.plazas() if p.geom_type == "Polygon"]
        self.piece_tree = shapely.STRtree(shapely.linestrings([(a, b) for a, b, *_ in self.pieces]))
        self.plaza_tree = shapely.STRtree(self.plazas)
        self.wall_tree = shapely.STRtree(t.walls + t.pads)
        self.tracks = [part for lines in t.surface.rail.values() for line in lines for part in shapely.get_parts(line)]
        self.track_tree = shapely.STRtree(self.tracks)
        self.wet_tree = shapely.STRtree(t.wet)
        self.plot_tree = shapely.STRtree([p for p, _ in t.plots])

    def streets(self, west, south, size, cell):
        """Metres to the edge of the street, above 0 on it."""
        window = shapely.box(west - 20, south - 20, west + size * cell + 20, south + size * cell + 20)
        pieces = [self.pieces[i] for i in self.piece_tree.query(window)]
        plazas = [self.plazas[i] for i in self.plaza_tree.query(window)]
        far = closed(paint_streets(pieces, size, cell, west, south) / cell, 7 / cell) * cell
        if plazas:
            far = np.maximum(far, ndimage.gaussian_filter(signed(draw(plazas, size, cell, west, south) > 0, cell), 1))
        return far

    def water(self, west, south, size, cell):
        window = shapely.box(west - 40, south - 40, west + size * cell + 40, south + size * cell + 40)
        wet = draw([self.terrain.wet[i].intersection(window) for i in self.wet_tree.query(window)], size, cell, west, south) > 0
        line = lambda start: start + (np.arange(size) + .5) * cell
        e, n = np.meshgrid(line(west), line(south))
        t = self.terrain
        return signed(wet | (t.sample(t.open_sea, e, n) > .5), cell)

    def square(self, west, south):
        """The pictures of one square and what grows on it: streets, water (or None), cover, and two lists of plants."""
        edge = (FRAME - SQUARE) / 2
        x, y = west - edge, south - edge
        streets, water = self.streets(x, y, FRAME, 1), self.water(x, y, FRAME, 1)
        streets = ndimage.gaussian_filter(np.maximum(streets, -2 * ROAD_REACH), .6)
        for points, wide, rail in self.crossings(west, south, 100) if water.max() > 0 else ():
            under = paint_streets([(a, b, wide + 8) for a, b in zip(points[:-1], points[1:])], FRAME, 1, x, y) > 0
            streets[under & (water > 0)] = -3                                                             # there is water under a bridge, no street
        small = ndimage.gaussian_filter(water, .7).reshape(FRAME // 2, 2, FRAME // 2, 2).mean((1, 3))
        line = lambda start: start + (np.arange(FRAME // 4) + .5) * 4
        e, n = np.meshgrid(line(x), line(y))
        t = self.terrain
        cover = Image.fromarray((np.dstack([t.sample(f, e, n) for f in (t.paved, t.green, t.sand)]).clip(0, 1) * 255).round().astype(np.uint8)[::-1])
        return picture(streets, ROAD_REACH), picture(small, WATER_REACH) if water.max() > -WATER_REACH else None, cover, *self.plants(west, south, streets, water)

    def crossings(self, west, south, rim=0):
        """Where streets and railways cross water in this square, and `rim` metres around it: [(points, width, is it a railway)], with a run-up on both banks."""
        window, out = shapely.box(west - rim, south - rim, west + SQUARE + rim, south + SQUARE + rim), []
        wet = [self.terrain.wet[i] for i in self.wet_tree.query(window.buffer(60))]
        wet = shapely.union_all([w.intersection(window.buffer(60)) for w in wet])
        shapely.prepare(wet)
        lines = [(part, width, group) for groups in self.terrain.surface.roads.values() for (_, group, width, _), all_of in groups.items() if group in TRACK
                 for line in all_of for part in shapely.get_parts(line) if part.intersects(window)]
        lines += [(track, 4.6, "rail") for track in (self.tracks[i] for i in self.track_tree.query(window, "intersects"))]
        for line, width, group in lines:
            for over in shapely.get_parts(shapely.line_merge(line.intersection(wet)) if line.intersects(wet) else shapely.Point().buffer(0)):
                if over.geom_type != "LineString" or not 2 < over.length < 400 or not window.contains(over.interpolate(.5, normalized=True)):
                    continue
                ends = sorted(line.project(shapely.Point(p)) for p in (over.coords[0], over.coords[-1]))
                low, high = max(0, ends[0] - 13), min(line.length, ends[1] + 13)
                part = shapely.ops.substring(line, low, high)
                if part.geom_type != "LineString" or part.length < 4:
                    continue
                x, y = over.interpolate(.5, normalized=True).coords[0]
                # A road that runs along a canal is no bridge: the water has to go on to both sides of it, farther than it is long.
                (ax, ay), (bx, by) = over.coords[0], over.coords[-1]
                long = max(math.hypot(bx - ax, by - ay), 1e-6)
                away = np.array([ay - by, bx - ax]) / long * (width / 2 + .3 * over.length)
                if over.length > 12 and not wet.contains(shapely.points([(x + away[0], y + away[1]), (x - away[0], y - away[1])])).all():
                    continue
                share = TRACK.get(group, 1)
                out.append((shapely.get_coordinates(part.segmentize(6)), width * (share + (1 - share) * float(self.terrain.sample(self.terrain.paved, [x], [y])[0])), group == "rail"))
        return out

    # --- plants -------------------------------------------------------------------------------
    def plants(self, west, south, streets, water):
        """(trees, undergrowth): rows of east, north (from the square's corner), kind, size, turn, chance."""
        t, edge = self.terrain, int((FRAME - SQUARE) / 2)
        dice = np.random.default_rng([int(west + 1e5), int(south + 1e5)])
        window = shapely.box(west - 20, south - 20, west + SQUARE + 20, south + SQUARE + 20)
        walls = shapely.STRtree([self.wall_tree.geometries[i] for i in self.wall_tree.query(window)])
        rails = shapely.STRtree([self.tracks[i] for i in self.track_tree.query(window)])
        border = None if t.region.contains(window) else t.region.exterior
        shapely.prepare(t.region)

        def spots(step, hectare):
            """Random points, about `hectare` of them where the map has that value, never two in one place."""
            count = int(SQUARE / step)
            i, j = np.meshgrid(np.arange(count), np.arange(count))
            x, y = ((k.ravel() + .5 + dice.uniform(-.42, .42, k.size)) * SQUARE / count for k in (i, j))
            keep = dice.random(x.size) < t.sample(hectare, x + west, y + south) * step * step / 1e4
            return x[keep], y[keep]

        def free(x, y, kinds, verge=1.6):
            room = np.array([ROOM[PLANTS[k]] for k in kinds])
            row, column = (np.clip(v.astype(int) + edge, 0, FRAME - 1) for v in (y, x))
            good = (streets[row, column] < -verge) & (water[row, column] < -1.5)
            at = shapely.points(x + west, y + south)
            if border is not None:                                                                        # no crown hangs over the edge of the region
                good &= shapely.contains(t.region, at) & (shapely.distance(border, at) > room * 1.5)
            for tree, least in ((walls, room), (rails, room * 0 + 4)):
                if len(tree.geometries):
                    pairs, far = tree.query_nearest(at, max_distance=8, return_distance=True, all_matches=False)
                    good[pairs[0][far < least[pairs[0]]]] = False
            return good

        x, y = spots(5.2, t.trees)
        look = lambda field: t.sample(field, x + west, y + south)
        sea, paved, wet, damp = look(t.from_sea), look(t.paved), -look(t.water), look(t.patches)
        weight = np.stack([.5 + 2.2 * smooth(900, 100, sea) + .9 * (damp > .6), .38 * (paved < .6), .8 - .3 * paved, .8 + .2 * paved, (.35 + .9 * smooth(80, 10, wet)) * (damp < .55)], 1)
        kinds = (dice.random((x.size, 1)) * weight.sum(1, keepdims=True) > np.cumsum(weight, 1)).sum(1).clip(0, 4)
        good = free(x, y, kinds)
        trees = [np.column_stack([x, y, kinds, dice.uniform(.72, 1.25, x.size)])[good]]

        # Coconuts, planted in rows that run another way in each field of 250 m.
        grid = np.stack(np.meshgrid(np.arange(-180, 181, 8.5), np.arange(-180, 181, 8.5)), -1).reshape(-1, 2)
        for column, row in np.ndindex(SQUARE // 250, SQUARE // 250):
            lean = math.radians(((west + column * 250) * 7 + (south + row * 250) * 13) / 250 * 19 % 90)
            x, y = (grid @ [[math.cos(lean), math.sin(lean)], [-math.sin(lean), math.cos(lean)]] + dice.normal(0, .55, grid.shape)).T
            inside = (np.abs(x) < 125) & (np.abs(y) < 125)
            x, y = x[inside] + column * 250 + 125, y[inside] + row * 250 + 125
            keep = dice.random(x.size) < t.sample(t.groves, x + west, y + south) * .93
            x, y = x[keep], y[keep]
            trees.append(np.column_stack([x, y, 0 * x, dice.uniform(.8, 1.15, x.size)])[free(x, y, np.zeros(x.size, int))])

        # Trees that are on the map, and rows of them along the main roads.
        real = np.array([(p.x - west, p.y - south) for p in t.surface.trees if 0 <= p.x - west < SQUARE and 0 <= p.y - south < SQUARE]).reshape(-1, 2)
        kinds = np.where(dice.random(len(real)) < .5, 1, 2)
        good = free(real[:, 0], real[:, 1], kinds, 0)
        trees.append(np.column_stack([real, kinds, dice.uniform(.6, .95, len(real))])[good])
        rows = self.avenues(west, south, dice)
        kinds = np.ones(len(rows), int)
        good = free(rows[:, 0], rows[:, 1], kinds, .8)
        trees.append(np.column_stack([rows, kinds, dice.uniform(.62, .85, len(rows))])[good])
        trees = np.concatenate(trees)

        x, y = spots(3.4, t.bushes)
        near = look(t.near_wall) if x.size == 0 else t.sample(t.water, x + west, y + south)
        weight = np.tile([.8, 1, .9, 1.1, 2.4], (x.size, 1))
        weight[:, 3:] *= 1 + 1.5 * smooth(60, 5, -near)[:, None]
        kinds = (dice.random((x.size, 1)) * weight.sum(1, keepdims=True) > np.cumsum(weight, 1)).sum(1).clip(0, 4) + 5
        good = free(x, y, kinds, .5)
        under = np.column_stack([x, y, kinds, dice.uniform(.7, 1.35, x.size)])[good]
        return self.pack(trees, dice), self.pack(under, dice)

    def avenues(self, west, south, dice):
        """Places for trees along main roads, everywhere but in the thick of the town. In the gardens of the rich also along the others."""
        t, out = self.terrain, []
        window = shapely.box(west, south, west + SQUARE, south + SQUARE)
        for i in self.piece_tree.query(window):
            a, b, wide, group, paved = self.pieces[i]
            main, long = group in ("trunk", "primary", "secondary"), float(np.hypot(*(b - a)))
            if group not in TRACK or group == "service" or long < 4:
                continue
            x, y = (a + b) / 2
            near = self.plot_tree.query_nearest(shapely.Point(x, y), max_distance=40, all_matches=False) if t.plots else []
            rich = len(near) and t.plots[near[0]][1] == "cinnamon-enclave"
            often = (.9 if main else .5) if rich else .6 if main and paved < .7 else 0
            along, side = (b - a) / long, np.array([-(b - a)[1], (b - a)[0]]) / long
            for hand in (-1, 1):
                for step in range(max(1, round(long / 15))):
                    if dice.random() < often * min(1, long / 15):
                        out.append(a + along * long * (step + .5) / max(1, round(long / 15)) + side * hand * (wide / 2 + 2.6) - (west, south))
        out = np.array(out).reshape(-1, 2)
        return out[((out >= 0) & (out < SQUARE)).all(1)]

    @staticmethod
    def pack(rows, dice):
        """Eight bytes a plant: east and north in 1/65 m, kind, size, turn, chance."""
        out = np.empty(len(rows), [("x", "<u2"), ("y", "<u2"), ("kind", "u1"), ("size", "u1"), ("turn", "u1"), ("chance", "u1")])
        out["x"], out["y"] = (np.clip(rows[:, i] / SQUARE * 65535, 0, 65535).round() for i in (0, 1))
        out["kind"], out["size"] = rows[:, 2], np.clip(rows[:, 3] * 100, 1, 255)
        out["turn"], out["chance"] = dice.integers(0, 256, (2, len(rows)))
        return out[np.argsort(out["kind"], kind="stable")]

    def whole(self, size=2048, cell=6):
        """The whole city in small pictures: streets, water and cover, for far away, and the swell of the sea and the colours of the water, for everywhere."""
        half = size * cell / 2
        streets = np.maximum(self.streets(-half, -half, size * 2, cell / 2), -2 * ROAD_REACH).reshape(size, 2, size, 2).mean((1, 3))
        t, line = self.terrain, -half + (np.arange(size) + .5) * cell
        water = signed(t.sample(t.water, *np.meshgrid(line, line)) > 0, cell)
        line = -half + (np.arange(size // 2) + .5) * cell * 2
        e, n = np.meshgrid(line, line)
        cover = np.dstack([t.sample(f, e, n) for f in (t.paved, t.green, t.sand)])
        return picture(streets, ROAD_REACH), picture(water, 127), Image.fromarray((cover.clip(0, 1) * 255).round().astype(np.uint8)[::-1]), *waters.pictures(t, size, cell, CELL)

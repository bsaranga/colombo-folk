"""Tools to model one landmark by hand from the generator's pieces.

x to the right, y into the picture, z up, in metres; the front looks towards -y and the origin is the middle
of the plot. Everything is made twice: "near", and "far" with a tenth of the triangles.
"""
import math
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Polygon, box

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "generator"))
import geometry as geo  # noqa: E402
from building import PARTS, SIZES, Building, Side, arch  # noqa: E402
from geometry import Outline, Wall, dot, sub  # noqa: E402
from mesh import WHITE, linear  # noqa: E402
from recipe import fill, merge  # noqa: E402

LANDMARKS = {}


def landmark(slug, **place):
    """Registers a function that models a landmark. place: see make.py."""
    def keep(build):
        LANDMARKS[slug] = {"build": build, "about": " ".join((build.__doc__ or "").split()), **place}
        return build
    return keep


def rect(x0, x1, y0, y1):
    """Corners of a rectangle, in the order that puts the outside on the right."""
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def polygon(radius, sides, x=0, y=0, start=0.0):
    return [(x + radius * math.cos(start + math.tau * (k + .5) / sides), y + radius * math.sin(start + math.tau * (k + .5) / sides)) for k in range(sides)]


class Model(Building):
    def __init__(self, level="near", **look):
        """look: settings of a recipe (colours, walls, condition …) that all of it shares."""
        self.shared = merge({"schemaVersion": 1, "type": "civic", "style": "british", "seed": 7, "condition": "good", "tower": "none", "portico": {"columns": 0}, "verandah": {"kind": "none"}}, look)
        self.prepare(fill({**self.shared, "plan": {"outline": [[0, 0], [10, 0], [10, 10], [0, 10]]}}), level)
        self.z, self.top, self.slope, self.ridge, self.columns_out = [0], -9, 1, 0, 0

    def paint(self, colour):
        """A colour: the name of one of the shared ones, '#rrggbb', or ready-made."""
        return self.ink[colour] if isinstance(colour, str) and colour in self.ink else linear(colour) if isinstance(colour, str) else WHITE if colour is None else colour

    # --- whole buildings -----------------------------------------------------------------------------
    def wing(self, wide=0, deep=0, x=0.0, y=0.0, turn=0.0, outline=None, z=0.0, **recipe):
        """A building from the generator as a part of this one. (x, y): its middle. turn: degrees, anticlockwise."""
        plan = {"outline": [list(p) for p in outline or rect(0, wide, 0, deep)], "front": recipe.pop("front", 0), **{k: recipe.pop(k) for k in ("courts", "shared") if k in recipe}}
        made = Building(fill({**merge(self.shared, recipe), "plan": plan}), self.level)
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        spin = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
        for material, pieces in made.mesh.pieces.items():
            for at, normal, uv, colour, index in pieces:
                self.mesh.add(material, at @ spin + (x, y, z), normal @ spin, uv, colour, index)
        return made

    # --- simple solids -------------------------------------------------------------------------------
    def box(self, x0, x1, y0, y1, z0, z1, material="plaster", colour="trim", skip="b"):
        """skip: faces nobody sees, of l r f k t b (left right front back top bottom)."""
        self.block(Side((x0, y0), (x1, y0)), 0, x1 - x0, y0 - y1, 0, z0, z1, material, self.paint(colour), skip)

    def slab(self, points, z0, z1, material="plaster", colour="trim", top=True):
        """Any outline, raised."""
        self.walls(points, z0, z1, material=material, colour=colour)
        if top:
            self.floor(Polygon(points), z1, material, self.paint(colour))

    def walls(self, points, z0, z1, part=None, every=4.2, sill=1.0, scale=None, material=None, colour=None, closed=True, only=None, bands=None, margin=.6, counts=None):
        """Walls along a path with a window in every bay. only: numbers of the walls that get windows.
        bands: (height, colour, colour) for stripes. counts: windows per wall, instead of `every`."""
        plain = self.surface()
        material, colour = material or plain[0], plain[1] if colour is None else self.paint(colour)
        n = len(points)
        for i in range(n if closed else n - 1):
            side, holes = Side(points[i], points[(i + 1) % n], Wall(key=f"{i}{z0:.1f}")), []
            if part and (only is None or i in only):
                p = PARTS[part]
                count = counts[i] if counts else max(0, round((side.long - 2 * margin) / every))
                w, h, head = p["opening"]
                room = min((z1 - z0 - sill - .25) / (h + p.get("top", .5)), (side.long - 2 * margin) / max(1, count) / p.get("width", w + .9))
                size = min(scale or 1.6, room)
                for k in range(count if size > .35 else 0):
                    s = margin + (side.long - 2 * margin) * (k + .5) / count
                    holes.append((s, z0 + sill, w * size, h * size, head))
                    self.part(part, side, s, z0 + sill, scale=size)
            if bands:
                self.striped(side, z0, z1, holes, material, bands)
            else:
                self.wall(side, z0, z1, holes, material, colour)

    def striped(self, side, z0, z1, holes, material, bands):
        high, *paints = bands
        count, size = max(1, round((z1 - z0) / high)), SIZES[material]
        high = (z1 - z0) / count
        cut = [Polygon([(s + x, sill + z) for x, z in (arch(w, h, 8) if head == "round" else [(-w / 2, 0), (w / 2, 0), (w / 2, h), (-w / 2, h)])]) for s, sill, w, h, head in holes] if self.near else []
        for k in range(count):
            strip = box(0, z0 + k * high, side.long, z0 + (k + 1) * high)
            for hole in cut:
                strip = strip.difference(hole)
            self.mesh.area(material, strip, lambda p: side.at(p[0], 0, p[1]), lambda p: (p[0] / size, p[1] / size), self.paint(paints[k % len(paints)]), normal=(*side.n, 0))

    def checks(self, x, y, profile, sectors=8, paints=("#26282a", "#f4f1e8"), facets=3):
        """A round shaft with a chequered coat. profile: [(radius, height)], one row of checks between each two."""
        for row, ((r0, z0), (r1, z1)) in enumerate(zip(profile, profile[1:])):
            for k in range(sectors):
                for f in range(facets if self.near else 1):
                    n = facets if self.near else 1
                    a, b = (math.tau * (k + (f + e) / n) / sectors for e in (0, 1))
                    spot = lambda r, t, z: (x + r * math.cos(t), y + r * math.sin(t), z)
                    normals = [np.array([math.cos(t), math.sin(t), (r0 - r1) / (z1 - z0)]) for t in (a, b, b, a)]
                    self.mesh.quad("plaster", [spot(r0, a, z0), spot(r0, b, z0), spot(r1, b, z1), spot(r1, a, z1)], [(a, z0 / 2), (b, z0 / 2), (b, z1 / 2), (a, z1 / 2)],
                                   linear(paints[(row + k) % 2]), normals)

    def hip(self, points, z, pitch=30, material=None, colour="roof", over=.6, limit=None, gables=()):
        """A sloping roof over any outline. limit: height at which it is cut off flat. Returns its height."""
        slope, material = math.tan(math.radians(pitch)), material or self.tiles
        edge = Outline(list(points), [Wall(key=str(i)) for i in range(len(points))]).inset(lambda w: -over if int(w.key) not in gables else -.25)
        z -= over * slope
        faces, flat = geo.roof(edge, [], limit / slope if limit else None, gables)
        size, steep, paint, peak = SIZES[material], math.hypot(1, slope), self.paint(colour), z
        for f in faces:
            self.mesh.area(material, f.area, lambda p: (*p, z + f.rise(p) * slope), lambda p: (dot(sub(p, f.a), f.d) / size, f.rise(p) * steep / size), paint)
            peak = max([peak] + [z + f.rise(p) * slope for g in getattr(f.area, "geoms", [f.area]) for p in g.exterior.coords])
        if flat is not None:
            self.floor(flat, z + limit, "lead", WHITE * .55)
        self.floor(edge.polygon(), z + .02, "plaster", self.ink["trim"] * .7, up=False)        # seen from below
        if self.near:
            self.run("fascia", edge.points, z - .12, True)
            if material.startswith("roof-"):
                keep, self.ink["roof"] = self.ink["roof"], paint
                for p, q, f, _ in geo.crests(faces):
                    self.crest((*p, z + f.rise(p) * slope), (*q, z + f.rise(q) * slope))
                self.ink["roof"] = keep
        return peak

    def pyramid(self, x, y, half, z, high, material=None, colour="roof", over=.5, finial=.7, deep=None):
        """A pointed roof on a square or oblong tower."""
        material, deep = material or self.tiles, deep or half
        pts, size, paint = rect(x - half - over, x + half + over, y - deep - over, y + deep + over), SIZES[material], self.paint(colour)
        for i in range(4):
            (ax, ay), (bx, by) = pts[i], pts[(i + 1) % 4]
            wide = math.dist(pts[i], pts[(i + 1) % 4])
            n = np.cross((bx - ax, by - ay, 0), (x - ax, y - ay, high))
            self.mesh.add(material, [(ax, ay, z), (bx, by, z), (x, y, z + high)], [n / np.linalg.norm(n)] * 3, [(0, 0), (wide / size, 0), (wide / size / 2, math.hypot(high, half) / size)], paint, [[0, 1, 2]])
        self.floor(Polygon(pts), z, "plaster", self.ink["trim"] * .7, up=False)
        if finial:
            self.spike(x, y, z + high - .15, finial)

    def spike(self, x, y, z, scale=1.0):
        self.part("finial", Side((x, y), (x + 1, y)), 0, z, 0, scale)

    def put(self, name, x, y, z, scale=1.0, tall=None, turn=0.0):
        """A part standing free, looking towards -y; turn: degrees, anticlockwise."""
        a = math.radians(turn)
        self.part(name, Side((x, y), (x + math.cos(a), y + math.sin(a))), 0, z, 0, scale, tall)

    def around(self, name, x, y, r, z, count, scale=1.0, start=0.0, tall=None, t=0.0):
        """Parts on a circle, looking outwards."""
        for k in range(count):
            a = start + math.tau * k / count
            p, d = (x + r * math.cos(a), y + r * math.sin(a)), (-math.sin(a), math.cos(a))
            self.part(name, Side(p, (p[0] + d[0], p[1] + d[1])), 0, z, t, scale, tall)

    def row(self, name, a, b, count, z, tall=None, scale=1.0, ends=True):
        """Parts at even distances from a to b, looking to the right of that direction."""
        side = Side(a, b)
        for k in range(count):
            s = side.long * (k / (count - 1) if ends else (k + .5) / count)
            self.part(name, side, s, z, 0, scale, tall)

    def round_wall(self, x, y, r, z0, z1, material="plaster", colour="walls", sides=None):
        self.lathe(material, x, y, [(r, z0), (r, z1)], self.paint(colour), sides or (32 if self.near else 16))

    def disc(self, x, y, r, z, material="plaster", colour="trim", sides=32):
        self.floor(Polygon(polygon(r, sides if self.near else sides // 2, x, y)), z, material, self.paint(colour))

    def onion(self, x, y, z, r, high, paints=("#b5402f", "#f3ece0"), ribs=12, finial=.6):
        """A bulbous dome in stripes, like a pomegranate."""
        shape = [(.62, 0), (.9, .12), (1, .3), (.95, .48), (.74, .66), (.42, .8), (.16, .92), (.05, 1)]
        shape = shape if self.near else shape[::2] + shape[-1:]
        tilt = [(p - q) * r / (high * (g - h)) for (p, h), (q, g) in zip(shape, shape[1:])]
        leans = [tilt[0], *[(a + b) / 2 for a, b in zip(tilt, tilt[1:])], tilt[-1]]
        for k in range(ribs):
            a, b = math.tau * k / ribs, math.tau * (k + 1) / ribs
            for i, ((p, h), (q, g)) in enumerate(zip(shape, shape[1:])):
                spot = lambda s, t, u: (x + r * s * math.cos(t), y + r * s * math.sin(t), z + high * u)
                normals = [np.array([math.cos(t), math.sin(t), n]) / math.hypot(1, n) for t, n in ((a, leans[i]), (b, leans[i]), (b, leans[i + 1]), (a, leans[i + 1]))]
                self.mesh.quad("plaster", [spot(p, a, h), spot(p, b, h), spot(q, b, g), spot(q, a, g)], [(a, h), (b, h), (b, g), (a, g)], self.paint(paints[k % len(paints)]), normals)
        if finial:
            self.spike(x, y, z + high - .1, finial)

    def vault(self, x0, x1, y0, y1, z, rise, along="y", material="glazing", colour=None, ends="", steps=10, ribs=6.0):
        """A half-round roof. ends: which of its ends, 0 and 1, get a fan window."""
        steps, size, paint = steps if self.near else 6, SIZES[material], self.paint(colour)
        turn = along == "x"
        (a0, a1), (c0, c1) = ((x0, x1), (y0, y1)) if turn else ((y0, y1), (x0, x1))
        middle, half = (c0 + c1) / 2, (c1 - c0) / 2
        spot = lambda s, u, grow=0.0: (lambda c, h: (s, c, h) if turn else (c, s, h))(middle - (half + grow) * math.cos(u), z + (rise + grow) * math.sin(u))
        gone = 0
        for k in range(steps):
            u, v = math.pi * k / steps, math.pi * (k + 1) / steps
            long = math.dist(spot(a0, u), spot(a0, v))
            corners = [spot(a0, u), spot(a1, u), spot(a1, v), spot(a0, v)]
            uv = [(a0 / size, gone / size), (a1 / size, gone / size), (a1 / size, (gone + long) / size), (a0 / size, (gone + long) / size)]
            if not turn:
                corners, uv = [corners[i] for i in (1, 0, 3, 2)], [uv[i] for i in (1, 0, 3, 2)]
            self.mesh.quad(material, corners, uv, paint)
            gone += long
        count = max(1, round((a1 - a0) / (ribs if self.near else ribs * 2)))
        for i in range(count + 1):                        # iron hoops
            s = a0 + (a1 - a0) * i / count
            for k in range(steps):
                u, v = math.pi * k / steps, math.pi * (k + 1) / steps
                corners = [spot(s - .16, u, .14), spot(s + .16, u, .14), spot(s + .16, v, .14), spot(s - .16, v, .14)]
                self.mesh.quad("lead", corners if turn else [corners[i] for i in (1, 0, 3, 2)], [(0, 0), (.2, 0), (.2, 1), (0, 1)], self.ink["trim"] * .9)
        for e in ends:
            at, out = (a0, -1) if e == "0" else (a1, 1)
            scale = half / 3.0
            side = (Side((at, middle + half * out * -1), (at, middle + half * out)) if turn else Side((middle - half * -out, at), (middle + half * -out, at)))
            side = side if dot(side.n, (out, 0) if turn else (0, out)) > 0 else Side(side.b, side.a)
            face = Polygon([(half - half * math.cos(math.pi * k / 16), z + rise * math.sin(math.pi * k / 16)) for k in range(17)])
            self.mesh.area("plaster", face, lambda p: side.at(p[0], 0, p[1]), lambda p: (p[0] / 2, p[1] / 2), self.ink["trim"], normal=(*side.n, 0))
            self.part("fan", side, half, z, scale * .1 + .05, scale * .88)

    def stairs(self, side, s0, s1, t, z, run=.34, rise=.17, low=0.0, cheeks=0.0):
        """Broad steps from height z down to `low`, starting t metres in front of a wall. cheeks: width of the walls beside them."""
        count = math.ceil((z - low) / rise)
        group = 1 if self.near else 4
        for k in range(0, count, group):
            top = z - (z - low) * (k + 1) / (count + 1)
            self.block(side, s0, s1, t + k * run - .02, t + min(count, k + group) * run, low, top, "stone", self.ink["stone"], "kb")
        if cheeks:
            out = count * run
            for s, e in ((s0 - cheeks, s0), (s1, s1 + cheeks)):
                for t0, t1, high in ((t, t + out * .5, z + .5), (t + out * .5, t + out + .3, low + (z - low) * .5 + .5)):
                    self.block(side, s, e, t0, t1, low, high, "stone", self.ink["stone"], "b")
        return t + count * run

    def entablature(self, points, z, high=1.5, balustrade=True, deep=.9, colour="trim", material=None):
        """The beam on top of columns: a ring of stone with a cornice, and a balustrade above."""
        material, paint, n = material or self.plaster, self.paint(colour), len(points)
        inner = Outline(list(points), [Wall(key=str(i)) for i in range(n)]).inset(lambda w: deep).points
        self.walls(points, z, z + high, material=material, colour=paint)
        self.walls(inner[::-1], z, z + high, material=material, colour=paint * .8)
        ring = Polygon(points, [inner])
        self.floor(ring, z, material, paint * .65, up=False)
        self.floor(ring, z + high, material, paint)
        self.run("cornice", points, z + high - .62, True)
        if balustrade:
            for i in range(n):
                side = Side(points[i], points[(i + 1) % n])
                if side.long < 1:
                    continue
                count = max(1, round(side.long / 4.2))
                self.railing("balustrade", side, 0, side.long, -.25, z + high)
                for k in range(count + 1) if self.near else (0,):
                    s = side.long * k / count
                    self.block(side, s - .28, s + .28, -.53, .03, z + high, z + high + 1.0, material, paint, "b")

    def temple(self, x0, x1, y0, y1, base, columns, every=4.2, floors=2, high=1.5, walk=1.9, column="column-ionic", window="window-sash", balustrade=True, open_sides=(0, 1, 2, 3), below="window-sash"):
        """A block with a stone ground floor and giant columns round the floors above. Returns the height of its walls."""
        outer, inner = rect(x0, x1, y0, y1), rect(x0 + walk, x1 - walk, y0 + walk, y1 - walk)
        self.walls(outer, 0, base, below, every, max(.9, base * .28), material="plaster-jointed", colour=self.ink["trim"] * .97)
        self.run("string", outer, base - .15, True)
        self.floor(Polygon(outer, [inner]), base, "stone", self.ink["stone"])
        top = base + columns
        for k in range(floors):
            self.walls(inner, base + columns * k / floors, base + columns * (k + 1) / floors, window, every, .9 if k == 0 else 1.0)
        self.floor(Polygon(outer, [inner]), top, self.plaster, self.ink["trim"] * .6, up=False)
        part = PARTS[column]
        scale, r = max(.8, min(1.9, (columns / part["height"]) ** .85)), .55
        for i in range(4):
            a, b = outer[i], outer[(i + 1) % 4]
            side = Side(a, b)
            count = max(2, round(side.long / every) + 1)
            for k in range(count if i in open_sides else 0):
                s = r + (side.long - 2 * r) * k / (count - 1)
                if k == count - 1 and (i + 1) % 4 in open_sides:
                    continue                              # the next side puts one on this corner
                self.part(column, side, s, base, -r, scale, columns)
            if i not in open_sides:
                self.block(side, 0, side.long, -walk, 0, base, top, self.plaster, self.ink["walls"], "kb")
        self.entablature(outer, top, high, balustrade)
        self.floor(Polygon(outer).buffer(-.8, join_style="mitre"), top + high - .1, "lead", WHITE * .5)
        return top + high

    def portico_on(self, side, s0, s1, t, z0, z1, count, column="column-ionic", back=0.0, pitch=17, lintel=1.5, relief=True):
        """Columns, a beam and a pediment in front of a wall, t metres out. back: how far the roof runs back."""
        part, high = PARTS[column], z1 - lintel - z0
        scale = max(.8, min(1.9, (high / part["height"]) ** .85))
        r = part["radius"] * scale + .12
        for k in range(count):
            self.part(column, side, s0 + r + (s1 - s0 - 2 * r) * k / (count - 1), z0, t - r, scale, high)
        for s in (s0 + r, s1 - r):
            rows = max(1, round((t - 2 * r) / ((s1 - s0) / (count - 1))))
            for k in range(1, rows + 1):
                self.part(column, side, s, z0, (t - r) * (1 - k / (rows + .6)), scale, high)
        self.block(side, s0, s1, 0, t, z1 - lintel, z1, self.plaster, self.ink["trim"], "kt")
        self.run("cornice", [side.at(s0, 0, 0)[:2], side.at(s0, t, 0)[:2], side.at(s1, t, 0)[:2], side.at(s1, 0, 0)[:2]], z1 - .62)
        keep, self.slope = self.slope, math.tan(math.radians(pitch))
        top, self.top = self.top, z1 if back else -9
        self.cross_roof(side, s0, s1, z1, t, pitch, "pediment")
        self.slope, self.top = keep, top

    def square_tower(self, x, y, half, stages, material=None, colour=None, corners=True, bands=None):
        """A square tower. stages: [(z0, z1, window or None, windows per side)], with a moulding between each two."""
        points = rect(x - half, x + half, y - half, y + half)
        for i, (z0, z1, window, count) in enumerate(stages):
            self.walls(points, z0, z1, window, sill=(z1 - z0) * .22, material=material, colour=colour, counts=[count] * 4 if window else None, bands=bands)
            last = i == len(stages) - 1
            self.run("cornice" if last else "string", points, z1 - (.62 if last else .12), True)
            if corners and self.near:
                for k in range(4):
                    side = Side(points[k], points[(k + 1) % 4])
                    self.quoins(side, 0, 1, z0, z1 - .15)
                    self.quoins(side, side.long, -1, z0, z1 - .15)
        self.floor(Polygon(points), stages[-1][1], "lead", WHITE * .6)
        return stages[-1][1]

    def clock_faces(self, x, y, half, z, scale=1.5, out=.02):
        points = rect(x - half, x + half, y - half, y + half)
        for k in range(4):
            self.part("clock", Side(points[k], points[(k + 1) % 4]), half, z, out, scale)

    def belvedere(self, x, y, z, r, high, count=8, colour="#7fa393", column="column-tuscan", finial=.9):
        """A ring of columns under a small dome."""
        sides = 24 if self.near else 12
        self.lathe(self.plaster, x, y, [(r * 1.18, z), (r * 1.18, z + .5), (r * .9, z + .52)], self.ink["trim"], sides)
        self.round_wall(x, y, r * .55, z + .5, z + high, colour=WHITE * .22, sides=8)
        self.around(column, x, y, r * .92, z + .5, count, max(.45, (high - .5) / PARTS[column]["height"]), tall=high - .5)
        self.lathe(self.plaster, x, y, [(r * .8, z + high), (r * 1.08, z + high), (r * 1.08, z + high + .45), (r * 1.25, z + high + .55), (r * 1.25, z + high + .7), (r, z + high + .75)], self.ink["trim"], sides)
        self.dome(x, y, z + high + .7, r * 1.02, r * 1.1, colour, sides, finial=finial)
        return z + high + .7 + r * 1.1

    def great_dome(self, x, y, z, r, drum, windows=12, high=None, colour="#7fa393", material="lead", ribs=12, lantern=1.8, finial=1.2, window="window-arch", columns=False):
        """A dome on a round drum with windows, and a lantern on top."""
        high, sides = high or r * 1.05, 32 if self.near else 16
        self.lathe(self.plaster, x, y, [(r * 1.12, z), (r * 1.12, z + drum * .14), (r * 1.02, z + drum * .16)], self.ink["trim"], sides)
        self.round_wall(x, y, r, z + drum * .14, z + drum, sides=sides)
        size = min(1.5, (drum * .7) / (PARTS[window]["opening"][1] + .5), math.tau * r / windows / (PARTS[window]["width"] + .5))
        self.around(window, x, y, r * (1 if self.near else 1.0), z + drum * .24, windows, size, t=.06)
        if columns:
            self.around("column-tuscan", x, y, r * 1.06, z + drum * .15, windows, max(.6, drum * .72 / 4.2), start=math.pi / windows, tall=drum * .78)
        self.lathe(self.plaster, x, y, [(r * 1.0, z + drum - .5), (r * 1.12, z + drum - .35), (r * 1.16, z + drum), (r * .98, z + drum + .25)], self.ink["trim"], sides)
        steps = 9 if self.near else 5
        profile = [(r * .98 * math.cos(math.pi / 2 * i / steps), z + drum + .2 + high * math.sin(math.pi / 2 * i / steps)) for i in range(steps)] + [(r * .1, z + drum + .2 + high)]
        self.lathe(material, x, y, profile, self.paint(colour), sides)
        if self.near and ribs:
            for k in range(ribs):
                a = math.tau * k / ribs
                for (r0, h0), (r1, h1) in zip(profile, profile[1:]):
                    spot = lambda q, h, off: (x + (q + .1) * math.cos(a) - off * math.sin(a), y + (q + .1) * math.sin(a) + off * math.cos(a), h + .05)
                    self.mesh.quad("lead", [spot(r0, h0, -.14), spot(r0, h0, .14), spot(r1, h1, .14), spot(r1, h1, -.14)], [(0, 0), (.1, 0), (.1, 1), (0, 1)], self.paint(colour) * .8)
        top = z + drum + high
        return self.belvedere(x, y, top - .2, lantern, lantern * 1.9, 8, colour, finial=finial) if lantern else top

    def awning(self, x0, x1, y0, y1, z0, z1, count, glass=True):
        """A sloping iron and glass roof from a wall at y1 down to slender columns at y0."""
        size = SIZES["glazing"]
        corners = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z1), (x0, y1, z1)]
        uv = [(x0 / size, 0), (x1 / size, 0), (x1 / size, (y1 - y0) / size), (x0 / size, (y1 - y0) / size)]
        self.mesh.quad("glazing" if glass else "roof-iron", corners, uv, WHITE)
        self.mesh.quad("lead", [(x, y, z - .05) for x, y, z in corners[::-1]], uv[::-1], WHITE * .6)
        side = Side((x0, y0), (x1, y0))
        self.block(side, 0, side.long, -.14, .06, z0 - .32, z0, "lead", self.ink["joinery"], "")
        self.strip("valance", side, 0, side.long, .07, z0 - .74)
        self.row("column-iron", (x0 + .4, y0 + .15), (x1 - .4, y0 + .15), count, 0, z0 - .3)

    def fence(self, points, z, name="railing-iron", colour=None, closed=True):
        for a, b in zip(points, points[1:] + points[:1] if closed else points[1:]):
            self.strip(name, Side(a, b), 0, math.dist(a, b), 0, z, None if colour is None else self.paint(colour))

    def minaret(self, x, y, r, z0, z1, paints=("#b5402f", "#f3ece0"), band=.9, dome=None, gallery=True):
        """A round striped turret under a pomegranate dome."""
        thin = r < .8
        count, sides = max(1, round((z1 - z0) / band / (1 if self.near else 2))), (8 if thin else 14) if self.near else (4 if thin else 6)
        count += 1 - count % 2                            # red at both ends
        for k in range(count):
            a, b = z0 + (z1 - z0) * k / count, z0 + (z1 - z0) * (k + 1) / count
            self.lathe("plaster", x, y, [(r, a), (r, b)], self.paint(paints[k % 2]), sides)
        self.lathe("plaster", x, y, [(r, z1 - .1), (r * 1.3, z1 + .35), (r * 1.3, z1 + .6), (r * .9, z1 + .62)], self.paint(paints[1]), sides)
        dome = dome or r * 1.25
        self.onion(x, y, z1 + .6, dome, dome * 2.0, paints, (8 if thin else 12) if self.near else (4 if thin else 8), finial=min(1, .25 + dome * .22) if self.near or not thin else 0)

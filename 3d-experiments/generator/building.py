"""Turns a complete recipe into triangles.

Order of work: tidy the outline and turn it so that the entrance faces -y; take porticoes and verandahs
out of it; stack the storeys; then walls with openings, parts from the kit, mouldings, and the roof.

Three levels: "near" uses the kit's simple shapes, whose detail is in their normal maps, "far" flat
pictures of them on plain walls, and "mass" only bare walls and the planes of the roof.
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box as rectangle
from shapely.ops import unary_union

import geometry as geo
from geometry import Outline, Wall, along, dot, sub, unit
from mesh import WHITE, Mesh, linear, offsets

HERE = Path(__file__).resolve().parent
KIT = json.loads((HERE.parent / "viewer" / "library" / "kit.json").read_text())
PARTS, TRIMS = KIT["parts"], KIT["trims"]
SIZES = {n: t["size"] for n, t in json.loads((HERE.parent / "library" / "textures" / "textures.json").read_text()).items()}
SLAB = .3                                                 # floor thickness
BEAM = .5                                                 # wall above the columns or arches, below the slab
HIGHEST_ROOF = 7.5
WEAR = {"excellent": 0, "good": .3, "worn": .65, "damaged": .85, "derelict": 1}


def arch(w, h, steps):
    """Round-headed opening, w wide and h high in the middle, from (0, 0)."""
    r = w / 2
    return [(-r, 0), (r, 0)] + [(r * math.cos(math.pi * i / steps), h - r + r * math.sin(math.pi * i / steps)) for i in range(steps + 1)]


class Side:
    """One wall seen from outside: s runs along it from left to right, t outwards, z up."""

    def __init__(self, a, b, wall=Wall()):
        self.a, self.b, self.wall = a, b, wall
        self.d = unit(a, b)
        self.n = (self.d[1], -self.d[0])                  # outwards
        self.long = math.dist(a, b)

    def at(self, s, t, z):
        x, y = along(self.a, self.d, s, self.n, t)
        return x, y, z

    def s_of(self, p):
        return dot(sub(p, self.a), self.d)


class Building:
    def __init__(self, recipe, level="near"):
        self.prepare(recipe, level)
        self.lay_out()
        if level == "mass":
            self.masses()
            return
        if recipe["type"] == "canopy":
            self.canopy()
            return
        self.storeys()
        self.verandahs()
        self.roof()
        self.portico()
        self.tower()
        self.turrets()

    def masses(self):
        """Its bulk, for when it is one of thousands."""
        self.r = {**self.r, "gable": self.r["gable"] if self.r["gable"] == "none" else "plain"}
        if self.r["type"] == "canopy":
            self.canopy()
        else:
            outer, yards = self.storey(len(self.z) - 2)
            for outline in (outer, *yards):
                for a, b, wall in outline.edges():
                    self.wall(Side(a, b, wall), 0, self.top, [], *self.surface())
            self.roof()
            self.turrets()
        for small in ("kit", "grand", "trim", "trim-open", "stone", "plaster-fallen"):
            self.mesh.pieces.pop(small, None)

    def prepare(self, recipe, level):
        """Colours and materials, and an empty mesh."""
        self.r, self.level, self.near, self.mesh = recipe, level, level == "near", Mesh()
        self.dice = lambda what: random.Random(f"{recipe['seed']}:{what}")
        self.wear = WEAR[recipe["condition"]]
        self.dutch = recipe["style"] == "dutch"
        faded = lambda c, by: c * (1 - by) + np.array([.42, .40, .36]) * by * 1.0
        c = recipe["colours"]
        self.ink = {"walls": faded(linear(c["walls"]), self.wear * .22), "trim": faded(linear(c["trim"]), self.wear * .22), "joinery": faded(linear(c["joinery"]), self.wear * .3),
                    "roof": linear(c["roof"]) * (1 - .3 * self.wear), "plain": WHITE, "stone": WHITE * .95}
        self.plaster = {"damaged": "plaster-worn", "worn": "plaster-worn", "derelict": "plaster-worn"}.get(recipe["condition"], "plaster")
        if recipe["walls"]["finish"] == "stone":
            self.plaster = "ashlar"
        self.tiles = "roof-" + recipe["roof"]["tiles"]
        self.standing = []                                # where columns are, so that corners get only one

    # --- the plan ------------------------------------------------------------------------------------
    def lay_out(self):
        plan = self.r["plan"]
        front = plan.get("front", 0)
        fronts = front if isinstance(front, list) else [front]
        raw, count = [tuple(p) for p in plan["outline"]], len(plan["outline"])
        points = geo.tidy(raw)

        def nearest(i):                                   # tidying renumbers walls, so find each one again by place
            p, q = raw[i], raw[(i + 1) % count]
            away = lambda k: LineString([points[k], points[(k + 1) % len(points)]]).distance(LineString([p, q]).interpolate(.5, normalized=True)) \
                + (0 if abs(dot(unit(points[k], points[(k + 1) % len(points)]), unit(p, q))) > .9 else 5)
            return min(range(len(points)), key=away)

        fronts, shared = [nearest(i) for i in fronts], {nearest(i) for i in plan.get("shared", [])}
        shared -= set(fronts)
        a, b = points[fronts[0]], points[(fronts[0] + 1) % len(points)]
        turn = -math.atan2(b[1] - a[1], b[0] - a[0])
        spin = lambda p: (p[0] * math.cos(turn) - p[1] * math.sin(turn), p[0] * math.sin(turn) + p[1] * math.cos(turn))
        points = [spin(p) for p in points]
        x0, y0, x1, y1 = Polygon(points).bounds
        self.size = (x1 - x0, y1 - y0)
        shift = lambda p: (round(p[0] - (x0 + x1) / 2, 4), round(p[1] - (y0 + y1) / 2, 4))
        points = [shift(p) for p in points]
        walls = []
        for i, a in enumerate(points):
            d = unit(a, points[(i + 1) % len(points)])
            role = "front" if d[0] > .7 or i in fronts else "rear" if d[0] < -.7 else "side"
            walls.append(Wall(role, i in shared, i == fronts[0], str(i)))
        self.plot = Outline(points, walls)
        self.yards = []
        for k, court in enumerate(plan.get("courts", [])):
            ring = [shift(spin(p)) for p in geo.tidy(court)][::-1]
            self.yards.append(Outline(ring, [Wall("court", key=f"c{k}.{i}") for i in range(len(ring))]))

        # The portico stands on the plot too, so the entrance front moves back to make room for it.
        self.columns_out, self.site = 0, self.plot
        p = self.r["portico"]
        main = Side(*self.plot.edge(fronts[0]))
        if p["columns"] and main.long > p["columns"] * 1.3 + 1:
            site = self.plot.inset(lambda w: p["depth"] if w.main else 0)
            if len(site) == len(self.plot) and self.roomy(site, self.yards):
                self.columns_out, self.site = p["depth"], site

        v = self.r["verandah"]
        self.has_verandah = lambda w: v["kind"] != "none" and w.role in v["sides"] and not w.shared
        self.depth, self.body, self.bodies = 0, self.site, self.yards
        for depth in (v["depth"], v["depth"] * .75, 1.2) if any(self.has_verandah(w) for o in (self.site, *self.yards) for w in o.walls) else ():
            body, bodies = self.site.inset(lambda w: depth if self.has_verandah(w) else 0), [y.inset(lambda w: depth if self.has_verandah(w) else 0) for y in self.yards]
            if len(body) == len(self.site) and all(len(b) == len(y) for b, y in zip(bodies, self.yards)) and self.roomy(body, bodies):
                self.depth, self.body, self.bodies = depth, body, bodies
                break                                     # else try a narrower one, or do without
        if not self.depth:
            self.has_verandah = lambda w: False
        self.floors_out = min(v["floors"], self.r["height"]["floors"]) if self.depth else 0

        h = self.r["height"]
        tall = [h["ground"]] + [h["floor"]] * (h["floors"] - 1)
        stretch = (h["walls"] - h["plinth"]) / sum(tall) if "walls" in h else 1
        self.z = [h["plinth"]]
        for t in tall:
            self.z.append(self.z[-1] + t * stretch)
        self.top = self.z[-1]

    @staticmethod
    def roomy(outline, yards):
        """Whether what is left inside the walls is still a building: in one piece, and nowhere under 2 m deep at a yard."""
        shape = outline.polygon()
        holes = [Polygon(y.points) for y in yards]
        if not shape.is_valid or not all(h.is_valid for h in holes):
            return False
        inner = shape.buffer(-1, join_style="mitre")
        return inner.geom_type == "Polygon" and inner.area > 4 and all(shape.buffer(-2, join_style="mitre").contains(h) for h in holes)

    def storey(self, i):
        """The outlines (outer, yards) that the walls of storey i stand on."""
        out = self.depth and i >= self.floors_out and self.r["verandah"]["above"] == "rooms"
        return (self.site, self.yards) if out or not self.depth else (self.body, self.bodies)

    def eaves_line(self):
        """The outlines that the main roof covers."""
        return (self.site, self.yards) if self.depth and self.floors_out == len(self.z) - 1 else self.storey(len(self.z) - 2)

    def entrance(self, outline):
        return next(Side(a, b, w) for a, b, w in outline.edges() if w.main)

    # --- small helpers ----------------------------------------------------------------------------------
    def surface(self, ground=False):
        """Material and colour of a wall."""
        w = self.r["walls"]
        if w["finish"] in ("brick", "banded"):
            return "brick-banded" if w["finish"] == "banded" else "brick", WHITE
        if ground and w["ground"] == "jointed":
            return "plaster-jointed", self.ink["trim"] * .96
        return self.plaster, self.ink["walls"]

    def part(self, name, side, s, z, t=0.0, scale=1.0, tall=None, turn=0):
        """Put a kit part on a wall, its origin at (s, z) and t metres in front. `tall` stretches a column."""
        part = PARTS[name]
        shapes = part.get("card") if not self.near and name not in ("vent", "fan") else None     # simple as they are, and not rectangles
        faces = shapes or part["low"]
        kinds = [(slot, np.array(f["at"]), np.array(f["normal"]), f) for slot, f in faces.items()]
        turns = [turn]
        if shapes:
            around = part.get("radius")
            for _, at, _, _ in kinds:
                at[:, 1] -= around * .8 if around else .02
            turns = [turn + k * math.pi / 2 for k in range(4)] if around else [turn]
        for slot, at, normal, face in kinds:
            if tall:
                low, high = part["stretch"]
                extra = tall / scale - part["height"]
                at = at.copy()
                at[:, 2] += np.clip((at[:, 2] - low) / (high - low), 0, 1) * extra
            for angle in turns:
                c, k = math.cos(angle), math.sin(angle)
                x, y = at[:, 0] * c - at[:, 1] * k, at[:, 0] * k + at[:, 1] * c
                nx, ny = normal[:, 0] * c - normal[:, 1] * k, normal[:, 0] * k + normal[:, 1] * c
                o = side.at(s, t, z)
                d, n = side.d, side.n
                place = np.column_stack([o[0] + (x * d[0] - y * n[0]) * scale, o[1] + (x * d[1] - y * n[1]) * scale, o[2] + at[:, 2] * scale])
                points = np.column_stack([nx * d[0] - ny * n[0], nx * d[1] - ny * n[1], normal[:, 2]])
                self.mesh.add(part.get("sheet", "kit"), place, points, face["uv"], self.ink[slot], face["index"])

    def run(self, name, path, z, closed=False, colour=None, out=0.0, only_near=False):
        """Sweep a moulding along a path in plan, outside on the right."""
        if only_near and not self.near or len(path) < 2:
            return
        t = TRIMS[name]
        points, v = t["profile"], t["v"]
        keep = range(len(points)) if self.near else t["far"]
        moves, count = offsets(path, closed), len(path)
        colour = self.ink[t["slot"]] if colour is None else colour
        at = lambda i, j: (path[i % count][0] + moves[i % count][0] * (points[j][0] + out), path[i % count][1] + moves[i % count][1] * (points[j][0] + out), z + points[j][1])
        gone, material = 0, "trim-open" if t["see_through"] else "trim"
        for i in range(count if closed else count - 1):
            a, b = path[i], path[(i + 1) % count]
            d = unit(a, b)
            u = lambda p: (gone + dot(sub(p, a), d)) / t["long"]
            for j, k in zip(keep, list(keep)[1:]):
                corners = [at(i, j), at(i + 1, j), at(i + 1, k), at(i, k)]
                self.mesh.quad(material, corners, [(u(corners[0]), v[j]), (u(corners[1]), v[j]), (u(corners[2]), v[k]), (u(corners[3]), v[k])], colour)
            gone += math.dist(a, b)
        if self.near and not closed and not t["see_through"] and len(points) > 2:
            for end in (0, count - 1):                    # close the cut ends
                n = (moves[end][0], moves[end][1])
                self.mesh.area(material, Polygon(points).buffer(0), lambda p: (path[end][0] + n[0] * (p[0] + out), path[end][1] + n[1] * (p[0] + out), z + p[1]),
                               lambda p: (.1 + p[0] / 4, v[0] + (v[-1] - v[0]) * .5), colour, flip=end == 0)

    def runs(self, outline, keep, cuts=()):
        """The stretches of an outline whose walls satisfy keep(wall), as paths: [(points, closed)].
        cuts: [(wall key, s0, s1)] to leave out."""
        pieces = []
        for a, b, w in outline.edges():
            side, start, here = Side(a, b), 0, []
            for _, s0, s1 in sorted(c for c in cuts if c[0] == w.key):
                here.append((start, s0))
                start = s1
            here.append((start, side.long))
            pieces += [(along(a, side.d, p), along(a, side.d, q)) for p, q in here if keep(w) and q - p > .05]
        paths = []
        for a, b in pieces:
            if paths and math.dist(paths[-1][-1], a) < .01:
                paths[-1].append(b)
            else:
                paths.append([a, b])
        if paths and math.dist(paths[-1][-1], paths[0][0]) < .01:
            if len(paths) == 1:
                return [(paths[0][:-1], True)]
            paths[0] = paths.pop() + paths[0][1:]
        return [(p, False) for p in paths]

    def block(self, side, s0, s1, t0, t1, z0, z1, material="plaster", colour=None, skip=""):
        """A box on a wall. skip: faces that nobody sees, of l r f k t b (left right front back top bottom)."""
        colour = self.ink["trim"] if colour is None else colour
        p, size = side.at, SIZES.get(material, 1)
        faces = {"f": [(s0, t1, z0), (s1, t1, z0), (s1, t1, z1), (s0, t1, z1)], "k": [(s1, t0, z0), (s0, t0, z0), (s0, t0, z1), (s1, t0, z1)],
                 "l": [(s0, t0, z0), (s0, t1, z0), (s0, t1, z1), (s0, t0, z1)], "r": [(s1, t1, z0), (s1, t0, z0), (s1, t0, z1), (s1, t1, z1)],
                 "t": [(s0, t1, z1), (s1, t1, z1), (s1, t0, z1), (s0, t0, z1)], "b": [(s0, t0, z0), (s1, t0, z0), (s1, t1, z0), (s0, t1, z0)]}
        for name, corners in faces.items():
            if name in skip:
                continue
            flat = {"f": lambda s, t, z: (s, z), "k": lambda s, t, z: (-s, z), "l": lambda s, t, z: (t, z), "r": lambda s, t, z: (-t, z)}.get(name, lambda s, t, z: (s, -t))
            self.mesh.quad(material, [p(*c) for c in corners], [(flat(*c)[0] / size, flat(*c)[1] / size) for c in corners], colour * (.7 if name == "b" else 1))

    def floor(self, shape, z, material, colour=WHITE, up=True):
        size = SIZES[material]
        self.mesh.area(material, shape, lambda p: (*p, z), lambda p: (p[0] / size, p[1] / size), colour, flip=not up)

    def ring(self, inner):
        """The ground between the outer outline and the walls: verandahs."""
        site = Polygon(self.site.points, [y.points for y in self.yards])
        return site.difference(Polygon(self.body.points, [y.points for y in self.bodies])).buffer(-.001, join_style="mitre") if inner else site

    # --- walls -----------------------------------------------------------------------------------------------
    def bays(self, side, wall):
        """Middles of the bays along a wall, and their width."""
        if side.long < 1.7:
            return [], 0
        want = self.r["bay"]
        count = max(1, round((side.long - .5) / want))
        if wall.main and not self.r["shops"]["front"] and count % 2 == 0:       # a door in the middle
            count += 1 if (side.long - .5) / (count + 1) > want * .78 else -1
        width = (side.long - .5) / count
        return [.25 + width * (i + .5) for i in range(count)], width

    def fits(self, name, width, tall, sheltered=False):
        """The scale at which a part fits a bay, or 0."""
        p = PARTS[name]
        high = (p["opening"][1] + p["top"] + (0 if sheltered and p["kind"] == "window" and p["sill"] == 0 else p["sill"]))
        scale = min(1.15 if p["kind"] != "shop" else 1.0, (tall - .32) / high, (width - .12) / p["width"])
        return scale if scale > .62 else 0

    def choose_part(self, i, wall, k, count, sheltered, dice):
        windows, shops = self.r["windows"], self.r["shops"]
        street, middle = wall.role == "front", k == count // 2
        if i == 0 and shops["front"] and shops["goods"]:
            return "door-goods" if wall.role in ("front", "rear") and (k - count // 2) % 2 == 0 else windows["ground"]
        if i == 0 and shops["front"] and street:
            return "shop-open" if dice.random() < shops["open"] else "shop-planks"
        if wall.main and middle and self.r["door"] != "none":
            if i == 0:
                return self.r["door"]
            if sheltered:
                return "window-louvre"
        if sheltered:
            return windows["verandah"]
        if street:
            return windows["ground" if i == 0 else "best" if i == 1 else "upper"]
        if i == 0 and wall.role == "rear" and middle:
            return "door-plain"
        return windows["side"]

    def storeys(self):
        for i in range(len(self.z) - 1):
            outer, yards = self.storey(i)
            z0, z1 = self.z[i] if i else (0 if not self.depth else self.z[0]), self.z[i + 1]
            for outline in (outer, *yards):
                for a, b, wall in outline.edges():
                    side = Side(a, b, wall)
                    sheltered = self.depth and i < self.floors_out and self.has_verandah(wall)
                    dice = self.dice(f"{wall.key}.{i}")
                    holes = []
                    if not wall.shared:
                        middles, width = self.bays(side, wall)
                        for k, s in enumerate(middles):
                            name = self.choose_part(i, wall, k, len(middles), sheltered, dice)
                            if name == "none":
                                continue
                            scale = self.fits(name, width, z1 - self.z[i] - (SLAB if sheltered else 0), sheltered)
                            if not scale and name == "window-venetian":
                                name = self.r["windows"]["upper"]
                                scale = self.fits(name, width, z1 - self.z[i]) if name != "none" else 0
                            if not scale and name not in ("window-barred", "none") and PARTS[name]["kind"] in ("window", "door"):
                                name = "window-barred"
                                scale = self.fits(name, width, z1 - self.z[i])
                            if not scale:
                                continue
                            p = PARTS[name]
                            w, h, head = p["opening"]
                            sill = self.z[i] + p["sill"] * min(scale, 1)
                            if p["kind"] == "window" and p["sill"] == 0 and not sheltered:
                                sill += .75                                 # a French window without a floor to step on to
                                if sill + (h + p["top"]) * scale > z1 - .05:
                                    scale = (z1 - .05 - sill) / (h + p["top"])
                            holes.append((s, sill, w * scale, h * scale, head))
                            self.part(name, side, s, sill, scale=scale)
                            if name == self.r["door"] and wall.main and self.r["lamps"] and self.near:
                                for e in (-1, 1):
                                    self.part("lamp", side, s + e * (p["width"] * scale / 2 + .3), self.z[i] + 2.0)
                            if p["kind"] == "shop" and self.r["shops"]["signs"]:
                                colour = linear(dice.choice(["#2f5a4a", "#7a2f25", "#33506b", "#8a6a2c", "#e9dcc0", "#3d3a36"]))
                                top = sill + (h + .16) * scale
                                if top + .62 < z1 - (SLAB if sheltered else .05):
                                    self.run("sign", [side.at(s - width / 2 + .12, 0, 0)[:2], side.at(s + width / 2 - .12, 0, 0)[:2]], top, colour=colour)
                    material, colour = self.surface(i == 0)
                    self.wall(side, z0, z1, holes, material, colour * (.74 if sheltered else 1))
                    self.fallen_plaster(side, z0, z1, holes)
                    if not sheltered and not wall.shared:
                        self.stains(side, z0, z1, holes, i == 0)
            self.mouldings(i, outer, yards)
        for yard in self.yards:
            self.floor(Polygon(yard.points[::-1]), .04, "floor-tile", WHITE * .9)

    def wall(self, side, z0, z1, holes, material, colour):
        """A flat wall. Far away the openings are painted on, so it stays whole."""
        shape = rectangle(0, z0, side.long, z1)
        if self.near:
            for s, sill, w, h, head in holes:
                hole = arch(w, h, 12) if head == "round" else [(-w / 2, 0), (w / 2, 0), (w / 2, h), (-w / 2, h)]
                shape = shape.difference(Polygon([(s + x, sill + z) for x, z in hole]))
        size = SIZES[material]
        low = 1 - .14 * (self.wear + .3) if z0 < 1.5 else 1
        self.mesh.area(material, shape, lambda p: side.at(p[0], 0, p[1]), lambda p: (p[0] / size, p[1] / size), lambda p: colour * (low if p[1] < z0 + .1 else 1),
                       normal=(*side.n, 0))

    def fallen_plaster(self, side, z0, z1, holes):
        """Patches where brick shows, clear of the openings."""
        if self.wear < .8 or self.r["walls"]["finish"] != "limewash":
            return
        dice = self.dice(f"fallen.{side.wall.key}.{z0:.1f}")
        taken = [rectangle(s - w * .75 - .1, sill - .3, s + w * .75 + .1, sill + h + .4) for s, sill, w, h, _ in holes]
        for _ in range(round(side.long * (z1 - z0) / (24 if self.wear < 1 else 7))):
            wide, high = dice.uniform(1.2, 3.4), dice.uniform(1.0, 2.4)
            if wide > side.long - .2 or high > z1 - z0 - .3:
                continue
            s, z = dice.uniform(.1, side.long - wide - .1), z0 + .05 + (z1 - z0 - high - .3) * dice.random() ** 1.6      # more of them low down
            here = rectangle(s, z, s + wide, z + high)
            if any(here.intersects(t) for t in taken):
                continue
            taken.append(here)
            u, v = dice.choice([(0, 0), (.5, 0), (0, .5), (.5, .5)])
            self.mesh.quad("plaster-fallen", [side.at(s, .009, z), side.at(s + wide, .009, z), side.at(s + wide, .009, z + high), side.at(s, .009, z + high)],
                           [(u, v), (u + .5, v), (u + .5, v + .5), (u, v + .5)], WHITE)

    def stains(self, side, z0, z1, holes, ground):
        """Rain runs below ledges and sills, and damp at the foot of the wall."""
        if not self.near or self.wear < .1:
            return
        dice, size = self.dice(f"stain.{side.wall.key}.{z0:.1f}"), SIZES["stain-run"]

        def patch(material, s0, s1, a, b, strength, top):
            u = dice.random() * 4
            for p, q in ((s0, s1),):
                corners = [side.at(p, .012, a), side.at(q, .012, a), side.at(q, .012, b), side.at(p, .012, b)]
                fade = [strength * (.0 if top else 1), strength * (1 if top else 0)]
                colours = np.array([[1, 1, 1, fade[0]], [1, 1, 1, fade[0]], [1, 1, 1, fade[1]], [1, 1, 1, fade[1]]])
                self.mesh.quad(material, corners, [(u + p / size, 0), (u + q / size, 0), (u + q / size, 1), (u + p / size, 1)], colours)

        if ground:
            patch("stain-damp", 0, side.long, z0, z0 + .5 + 1.3 * self.wear, min(1, self.wear * 1.1), False)
        if not self.dutch or z1 > self.top - .1 or z1 not in self.z:        # below a ledge; plain Dutch walls have none between storeys
            high = z1 - .02
            patch("stain-run", 0, side.long, max(z0, high - 1.0 - 1.2 * self.wear), high, self.wear, True)
        for s, sill, w, h, head in holes:
            if sill > z0 + .7 and dice.random() < .4 + self.wear / 2:
                patch("stain-run", s - w * .62, s + w * .62, max(z0, sill - .1 - 1.1 * self.wear - .5 * dice.random()), sill - .1, min(1, self.wear * 1.2), True)

    def mouldings(self, i, outer, yards):
        """What runs around the walls of one storey."""
        open_air = lambda w: not w.shared and not (self.depth and i < self.floors_out and self.has_verandah(w))
        last = i == len(self.z) - 2
        for outline in (outer, *yards):
            if i == 0 and self.z[0] > .05:
                foot = self.site if outline is self.body else self.yards[self.bodies.index(outline)] if outline in self.bodies else outline
                for path, closed in self.runs(foot, lambda w: not w.shared):
                    self.plinth(path, closed)
            if not last and not self.dutch:
                for path, closed in self.runs(outline, open_air):
                    self.run("string", path, self.z[i + 1] - .1, closed)
            if last and (self.r["roof"]["shape"] in ("parapet", "mansard") or not self.dutch):
                eaves, _ = self.eaves_line()
                if outline is eaves or outline in self.eaves_line()[1]:
                    big = self.r["roof"]["shape"] in ("parapet", "mansard")
                    for path, closed in self.runs(outline, lambda w: not w.shared):
                        self.run("cornice" if big else "cornice-plain", path, self.top - (.62 if big else .42), closed)
        if self.r["walls"]["corners"] == "none":
            return
        for outline in (outer, *yards):
            n = len(outline)
            for k in range(n):
                one, two = Side(*outline.edge(k - 1), outline.walls[k - 1]), Side(*outline.edge(k), outline.walls[k])
                if geo.cross(one.d, two.d) < .3:
                    continue
                z0, z1 = (self.z[i] if i else 0), self.z[i + 1] - (.0 if last else .1)
                for side, s, way in ((one, one.long, -1), (two, 0, 1)):
                    if not open_air(side.wall) or side.long < 2:
                        continue
                    if self.r["walls"]["corners"] == "quoins":
                        self.quoins(side, s, way, z0, z1)
                    else:
                        self.block(side, *sorted((s, s + way * .5)), 0, .09, z0, z1, self.plaster, skip="kb" + ("r" if way < 0 else "l"))
            if self.r["walls"]["corners"] == "pilasters":
                for a, b, w in outline.edges():
                    if w.role == "front" and open_air(w):
                        side = Side(a, b, w)
                        middles, width = self.bays(side, w)
                        if width > 2.6:
                            for s in middles[:-1]:
                                self.block(side, s + width / 2 - .19, s + width / 2 + .19, 0, .09, self.z[i] if i else 0, self.z[i + 1] - (0 if last else .1), self.plaster, skip="kbt")

    def quoins(self, side, s, way, z0, z1):
        t = TRIMS["quoin"]
        a, b = t["v"][0], t["v"][-1]
        o, wide = t["profile"][0]
        far = s + way * .5
        corners = [side.at(s, o, z0), side.at(far, o, z0), side.at(far, o, z1), side.at(s, o, z1)]
        uv = [(z0 / 4, a), (z0 / 4, b), (z1 / 4, b), (z1 / 4, a)]
        if way < 0:
            corners, uv = [corners[k] for k in (1, 0, 3, 2)], [uv[k] for k in (1, 0, 3, 2)]
        self.mesh.quad("trim", corners, uv, self.ink["trim"])

    def plinth(self, path, closed):
        moves, count, z, size = offsets(path, closed), len(path), self.z[0], SIZES["stone"]
        at = lambda i, t, h: (path[i % count][0] + moves[i % count][0] * t, path[i % count][1] + moves[i % count][1] * t, h)
        gone = 0
        for i in range(count if closed else count - 1):
            far = gone + math.dist(path[i], path[(i + 1) % count])
            for (t0, h0), (t1, h1) in (((.08, 0), (.08, z)), ((.08, z), (-.02, z + .015))):
                self.mesh.quad("stone", [at(i, t0, h0), at(i + 1, t0, h0), at(i + 1, t1, h1), at(i, t1, h1)],
                               [(gone / size, h0 / size), (far / size, h0 / size), (far / size, (h1 + t0 - t1) / size), (gone / size, (h1 + t0 - t1) / size)], self.ink["stone"])
            gone = far

    def steps(self, side, s0, s1, t):
        """Steps from the street up to the ground floor, starting t metres in front of the wall."""
        z = self.z[0]
        count = math.ceil(z / .18)
        if z < .12:
            return
        for k in range(count):
            out = t + .32 * (count - k)
            self.block(side, s0, s1, t + (.32 * (count - k - 1) if k < count - 1 else -.05), out, 0, z * (k + 1) / count - (0 if k < count - 1 else .005), "stone", self.ink["stone"], "kb")

    # --- verandahs ------------------------------------------------------------------------------------------------
    def supports(self, outer, inner, wall):
        """Where the columns of a verandah stand, along its outer edge."""
        middles, width = self.bays(inner, wall)
        shift = outer.s_of(inner.a)
        edges = [shift + .25 + width * i for i in range(len(middles) + 1)] if middles else []
        ends = [.32, outer.long - .32]
        return ends[:1] + [s for s in edges if ends[0] + 1.1 < s < ends[1] - 1.1] + ends[1:]

    def verandahs(self):
        """The open side: columns or arches, floors, railings, and a roof if nothing is above."""
        if not self.depth:
            entrance = self.entrance(self.site)
            if not self.columns_out:
                self.door_steps(entrance, entrance)
            return
        v, last = self.r["verandah"], len(self.z) - 1
        ground, covered = self.ring(True), self.floors_out == last
        rooms = not covered and v["above"] == "rooms"
        lean = not covered and not rooms
        self.lean = (self.z[self.floors_out] - .3, self.z[self.floors_out] + min(.55, self.depth * .28)) if lean else None
        self.floor(ground, self.z[0], "floor-tile" if self.dutch or self.r["type"] != "civic" else "floor-checker", WHITE * .85)
        ceilings = [self.floors_out] if v["tall"] else range(1, self.floors_out + 1)
        for i in ceilings:
            if not (lean and i == self.floors_out):
                self.floor(ground, self.z[i] - (SLAB if i < last or rooms else .06), "plaster", self.ink["trim"] * .62, up=False)
            if i < self.floors_out:
                self.floor(ground, self.z[i], "floor-tile", WHITE * .85)
        sides = [(Side(a, b, w), Side(*inside.edge(k), w)) for outline, inside in ((self.site, self.body), *zip(self.yards, self.bodies))
                 for k, (a, b, w) in enumerate(outline.edges()) if self.has_verandah(w)]
        for outer, inner in sides:
            stands = self.supports(outer, inner, outer.wall)
            tiers = [(0, self.floors_out)] if v["tall"] else [(i, i + 1) for i in range(self.floors_out)]
            for i, j in tiers:
                top = self.z[j] - (.3 if lean and j == self.floors_out else 0)
                arcade = v["kind"] == "arcade" and i == 0
                gap = self.gap(outer) if i < self.r["portico"]["floors"] else None
                if arcade:
                    self.arches(outer, stands, self.z[i], top)
                else:
                    self.colonnade(outer, stands, self.z[i], top, i, gap, covered or lean)
            if outer.wall.main and not self.columns_out:
                self.door_steps(outer, inner)
            for p, q, wall in ((outer.a, inner.a, self.before(outer.wall)), (outer.b, inner.b, self.after(outer.wall))):
                if wall.shared:
                    self.party_arch(p, q, outer, v["tall"])
        if lean:
            self.lean_to(sides)

    def before(self, wall, step=-1):
        """The wall to the left of this one, seen from outside."""
        walls = next(o.walls for o in (self.site, *self.yards) if wall in o.walls)
        return walls[(walls.index(wall) + step) % len(walls)]

    def after(self, wall):
        return self.before(wall, 1)

    def party_arch(self, p, q, outer, tall):
        """Where a verandah ends at a neighbour: a wall across it with an arch, so that a row of shops
        shares one covered footpath."""
        inwards = dot(unit(p, q), (-outer.n[0], -outer.n[1])) > 0
        a, b = (p, q) if dot(sub(p, outer.a), outer.d) < outer.long / 2 else (q, p)         # outside: away from this verandah
        side = Side(b, a) if inwards else Side(a, b)
        material, colour = self.plaster, self.ink["walls"]
        for i, j in [(0, self.floors_out)] if tall else [(i, i + 1) for i in range(self.floors_out)]:
            z0, z1, wide = self.z[i], self.z[j], side.long - .9
            shape = rectangle(0, z0 if i else 0, side.long, z1)
            if j == self.floors_out and self.lean:        # cut to the slope of the roof on it
                low, high = self.lean
                left, right = (low, high) if dot(side.d, outer.n) < 0 else (high, low)
                foot = z0 if i else 0
                shape = Polygon([(0, foot), (side.long, foot), (side.long, right), (0, left)])
                z1 = low
            if i == 0 and wide > .8:
                shape = shape.difference(Polygon([(side.long / 2 + x, z0 + z) for x, z in arch(wide, min(z1 - z0 - .7, 2.4 + wide / 2), 12 if self.near else 6)]))
            size = SIZES[material]
            for t, flip in ((0, False), (-.3, True)):
                self.mesh.area(material, shape, lambda s: side.at(s[0], t, s[1]), lambda s: (s[0] / size, s[1] / size), colour * (.75 if flip else 1), flip=flip,
                               normal=np.array((*side.n, 0)) * (-1 if flip else 1))

    def gap(self, side):
        """The stretch of the entrance front that the portico covers."""
        if not (self.columns_out and side.wall.main):
            return None
        half = self.portico_width() / 2
        return side.long / 2 - half, side.long / 2 + half

    def door_steps(self, outer, inner):
        if self.r["shops"]["front"]:
            self.steps(outer, .3, outer.long - .3, .08)
            return
        middles, width = self.bays(inner, inner.wall)
        if middles and self.r["door"] != "none":
            s = outer.s_of(inner.a) + middles[len(middles) // 2]
            self.steps(outer, s - 1.5, s + 1.5, .08)

    def colonnade(self, side, stands, z0, z1, storey, gap, timbered):
        v = self.r["verandah"]
        name = v["column"]
        p = PARTS[name]
        slim = name == "column-post"
        lintel = .3 if slim else BEAM
        high = z1 - lintel - z0
        scale = max(.75, min(1.45, (high / p["height"]) ** .8))
        inside = -.3 if not slim else -.16
        for s in stands:
            spot = side.at(s, inside, z0)
            if all(math.dist(spot, other) > .95 for other in self.standing):
                self.standing.append(spot)
                self.part(name, side, s, z0, inside, scale, high)
        if slim:
            a, b = side.at(.05, inside, 0)[:2], side.at(side.long - .05, inside, 0)[:2]
            self.run("beam", [a, b], z1 - lintel, colour=self.ink["joinery"])
        else:
            self.block(side, 0, side.long, inside - .22, -.02, z1 - lintel, z1, self.plaster, self.ink["trim"], "tlr" if not self.near else "t")
            if self.near and storey + 1 < len(self.z) - 1 and not self.dutch:
                self.run("string", [side.at(0, -.02, 0)[:2], side.at(side.long, -.02, 0)[:2]], z1 - .1)
        spans = [(a + p["radius"] * scale, b - p["radius"] * scale) for a, b in zip(stands, stands[1:])]
        if v["valance"] and self.near and timbered:
            for a, b in spans:
                self.strip("valance", side, a, b, inside, z1 - lintel - .4)
        if storey and v["railing"] != "none" and not v["tall"]:
            for a, b in spans:
                self.railing(v["railing"], side, a, b, inside, z0)
        elif not storey and v["railing"] == "railing-timber" and slim and self.z[0] > .4:
            for a, b in spans:
                if not (side.wall.main and a < side.long / 2 < b) and not (gap and gap[0] < (a + b) / 2 < gap[1]):
                    self.railing("railing-timber", side, a, b, inside, z0)

    def strip(self, name, side, s0, s1, t, z, colour=None):
        """A flat see-through strip, such as a railing."""
        trim = TRIMS[name]
        high, (v0, v1) = trim["profile"][-1][1], (trim["v"][0], trim["v"][-1])
        self.mesh.quad("trim-open", [side.at(s0, t, z), side.at(s1, t, z), side.at(s1, t, z + high), side.at(s0, t, z + high)],
                       [(s0 / 4, v0), (s1 / 4, v0), (s1 / 4, v1), (s0 / 4, v1)], self.ink[trim["slot"]] if colour is None else colour)

    def railing(self, name, side, s0, s1, t, z):
        if name == "balustrade":
            self.block(side, s0, s1, t - .11, t + .11, z, z + .14, self.plaster, self.ink["trim"], "blr")
            self.strip("balustrade", side, s0, s1, t, z + .14)
            self.run("rail", [side.at(s0, t, 0)[:2], side.at(s1, t, 0)[:2]], z + .76)
        else:
            self.strip(name, side, s0, s1, t, z)

    def arches(self, side, stands, z0, z1):
        """A wall with round arches, one to a bay."""
        material, colour = self.surface(True)
        holes, thick, size = [], .45, SIZES[material]
        for a, b in zip(stands, stands[1:]):
            wide = min(b - a - .55, 3.6)
            if wide > .9:
                high = min(z1 - z0 - .75, wide / 2 + 2.9)
                holes.append(((a + b) / 2, wide, high))
        shape = rectangle(0, z0, side.long, z1)
        steps = 12 if self.near else 6
        cut = [[(s + x, z0 + z) for x, z in arch(w, h, steps)] for s, w, h in holes]
        for hole in cut:
            shape = shape.difference(Polygon(hole))
        for t, flip, shade in ((0, False, 1), (-thick, True, .7)):
            self.mesh.area(material if t == 0 else self.plaster, shape, lambda p: side.at(p[0], t, p[1]), lambda p: (p[0] / size, p[1] / size), colour * shade, flip=flip,
                           normal=np.array((*side.n, 0)) * (-1 if flip else 1))
        for (s, w, h), hole in zip(holes, cut):
            loop, gone = hole[1:] + hole[:1], 0
            for p, q in zip(loop, loop[1:]):
                far = gone + math.dist(p, q)
                self.mesh.quad(self.plaster, [side.at(p[0], -thick, p[1]), side.at(q[0], -thick, q[1]), side.at(q[0], 0, q[1]), side.at(p[0], 0, p[1])],
                               [(0, gone / 2), (0, far / 2), (thick / 2, far / 2), (thick / 2, gone / 2)], self.ink["trim"] * .85)
                gone = far
            if self.near:
                middle, r = z0 + h - w / 2, w / 2
                self.rim("archivolt", side, [(s - r * math.cos(math.pi * i / steps), middle + r * math.sin(math.pi * i / steps)) for i in range(steps + 1)][::-1], 0, inner=True)
                for e in (-1, 1):
                    self.block(side, s + e * r - .16 + e * .13, s + e * r + .16 + e * .13, 0, .07, middle - .14, middle, self.plaster, self.ink["trim"], "k")
        if not self.dutch:
            self.run("string", [side.at(0, 0, 0)[:2], side.at(side.long, 0, 0)[:2]], z1 - .1)
        self.stains(side, z0, z1, [], True)

    def rim(self, name, side, path, t, inner=False, back=0.0):
        """A moulding along a curve on a wall, given as (s, z) with the outside on the right. The moulding's
        top lies on the curve, or its foot if inner. back: also cover the edge, this deep."""
        trim = TRIMS[name]
        points, v = trim["profile"], trim["v"]
        keep = list(range(len(points))) if self.near and not inner else [0, 2, 4, 5] if inner else trim["far"]
        moves, tall, n3 = offsets(path, False), points[-1][1], np.array((*side.n, 0.0))
        lift = lambda i, h: (path[i][0] + moves[i][0] * (h if inner else h - tall), path[i][1] + moves[i][1] * (h if inner else h - tall))
        flat = lambda m: np.array([side.d[0] * m[0], side.d[1] * m[0], m[1]]) / (math.hypot(*m) or 1)
        gone, colour = 0, self.ink[trim["slot"]]
        for i in range(len(path) - 1):
            p, q = path[i], path[i + 1]
            far, d = gone + math.dist(p, q), unit(p, q)
            own = (d[1], -d[0])
            ends = [flat(m) if dot(m, own) / (math.hypot(*m) or 1) > .93 else flat(own) for m in (moves[i], moves[i + 1])]
            for j, k in zip(keep, keep[1:]):
                (o0, h0), (o1, h1) = points[j], points[k]
                size = math.hypot(o1 - o0, h1 - h0) or 1
                normal = [n3 * (h1 - h0) / size + e * (o0 - o1) / size for e in ends]
                a, b, c, e = lift(i, h0), lift(i + 1, h0), lift(i + 1, h1), lift(i, h1)
                corners = [side.at(a[0], t + o0, a[1]), side.at(e[0], t + o1, e[1]), side.at(c[0], t + o1, c[1]), side.at(b[0], t + o0, b[1])]
                self.mesh.quad("trim", corners, [(gone / 4, v[j]), (gone / 4, v[k]), (far / 4, v[k]), (far / 4, v[j])], colour, [normal[0], normal[0], normal[1], normal[1]])
            if back:
                top = points[-1][0]
                corners = [side.at(p[0], t + top, p[1]), side.at(p[0], t - back, p[1]), side.at(q[0], t - back, q[1]), side.at(q[0], t + top, q[1])]
                self.mesh.quad(self.plaster, corners, [(gone / 2, 0), (gone / 2, back / 2), (far / 2, back / 2), (far / 2, 0)], colour * .95, [ends[0], ends[0], ends[1], ends[1]])
            gone = far

    def lean_to(self, sides):
        """The low roof over a verandah that is one storey lower than the walls behind it."""
        over, size = min(self.r["roof"]["overhang"], .4), SIZES[self.tiles]
        low, high = self.lean
        slope = (high - low) / self.depth
        for outer, inner in sides:
            ends = []                                     # square off where the next wall has no verandah
            for mine, other in ((outer.a, inner.a), (outer.b, inner.b)):
                ends.append((sub(mine, other)[0] * over / self.depth, sub(mine, other)[1] * over / self.depth))
            a, b = [(p[0] + e[0], p[1] + e[1]) for p, e in zip((outer.a, outer.b), ends)]
            rim = low - over * slope
            corners = [(*a, rim + .1), (*b, rim + .1), (*inner.b, high + .1), (*inner.a, high + .1)]
            length = math.hypot(self.depth + over, high - rim)
            uv = [(outer.s_of(a) / size, 0), (outer.s_of(b) / size, 0), (outer.s_of(inner.b) / size, length / size), (outer.s_of(inner.a) / size, length / size)]
            self.mesh.quad(self.tiles, corners, uv, self.ink["roof"])
            v = TRIMS["eaves"]["v"]
            self.mesh.quad("trim", [(*inner.a, high - .02), (*inner.b, high - .02), (*b, rim - .02), (*a, rim - .02)],
                           [(outer.s_of(inner.a) / 4, v[1]), (outer.s_of(inner.b) / 4, v[1]), (outer.s_of(b) / 4, v[0]), (outer.s_of(a) / 4, v[0])], WHITE * .8)
            self.run("fascia", [a, b], rim - .08, colour=self.ink["trim"])
            for p, q in ((outer.a, inner.a), (outer.b, inner.b)):       # close the open ends
                if abs(dot(unit(p, q), outer.d)) < .05:
                    way = [(*p, low), (*q, low), (*q, high)]
                    n = np.cross(np.subtract(way[1], way[0]), np.subtract(way[2], way[0]))
                    out = np.array((*(outer.d if p == outer.b else (-outer.d[0], -outer.d[1])), 0))
                    way = way if np.dot(n, out) > 0 else [way[0], way[2], way[1]]
                    self.mesh.add(self.plaster, way, [out] * 3, [(0, 0), (1, 0), (1, .5)], self.ink["walls"], [[0, 1, 2]])

    # --- portico ----------------------------------------------------------------------------------------------------------
    def portico_width(self):
        p = self.r["portico"]
        side = self.entrance(self.site)
        middles, width = self.bays(self.entrance(self.body), self.entrance(self.body).wall)
        step = width if len(middles) >= p["columns"] - 1 and width < 4.6 else 3.2
        return min(step * (p["columns"] - 1) + 1.1, side.long - .4)

    def portico(self):
        """Columns, a beam and a pediment in front of the entrance."""
        if not self.columns_out:
            return
        p, side, deep = self.r["portico"], self.entrance(self.site), self.columns_out
        s0, s1 = self.gap(side)
        reach = min(p["floors"], len(self.z) - 1)
        z0, z1 = self.z[0], self.z[reach]
        lintel = .75 if reach > 1 else .55
        name, high = p["column"], z1 - lintel - z0
        part = PARTS[name]
        scale = max(.8, min(1.7, (high / part["height"]) ** .85))
        self.block(side, s0 - .15, s1 + .15, 0, deep, 0, z0, "stone", self.ink["stone"], "kbt")
        self.floor(Polygon([side.at(s, t, 0)[:2] for s, t in ((s0 - .15, deep), (s1 + .15, deep), (s1 + .15, 0), (s0 - .15, 0))]), z0, "floor-checker", WHITE * .9)
        self.steps(side, s0 + .1, s1 - .1, deep)
        r = part["radius"] * scale
        front = [s0 + .5 + (s1 - s0 - 1) * i / (p["columns"] - 1) for i in range(p["columns"])]
        for s in front:
            self.part(name, side, s, z0, deep - .45, scale, high)
        for s in (front[0], front[-1]):                                    # against the wall
            self.part(name, side, s, z0, r * .5, scale, high)
        for i in range(1, reach):                                            # a balcony on each floor that the columns pass
            self.block(side, front[0], front[-1], 0, deep - .5, self.z[i] - SLAB, self.z[i], "plaster", self.ink["trim"], "k")
            for a, b in zip(front, front[1:]):
                self.railing("balustrade" if not self.dutch else "railing-timber", side, a, b, deep - .6, self.z[i])
        path = [side.at(s0 + .08, 0, 0)[:2], side.at(s0 + .08, deep - .08, 0)[:2], side.at(s1 - .08, deep - .08, 0)[:2], side.at(s1 - .08, 0, 0)[:2]]
        self.block(side, s0 + .08, s1 - .08, 0, deep - .08, z1 - lintel, z1, "plaster", self.ink["trim"], "kt")
        big = reach > 1
        self.run("cornice" if big else "cornice-plain", path, z1 - (.62 if big else .36))
        self.cross_roof(side, s0, s1, z1, deep, 22 if not self.dutch else 30, "pediment")

    def cross_roof(self, side, s0, s1, z, out, pitch, kind):
        """A small roof running back from a gable or pediment into the main one."""
        middle, half, slope = (s0 + s1) / 2, (s1 - s0) / 2 + (.3 if kind == "pediment" else 0), math.tan(math.radians(pitch))
        rise = half * slope
        on_roof = self.r["roof"]["shape"] != "parapet" and abs(z - self.top) < .1
        back = rise / self.slope if on_roof else 0
        size = SIZES[self.tiles]
        length = math.hypot(half, rise)
        for e in (-1, 1):
            foot, peak = middle + e * half, middle
            corners = [side.at(foot, out + (.36 if kind == "pediment" else -.1), z + .05), side.at(foot, -.05, z + .05), side.at(peak, -back - .15, z + rise + .05), side.at(peak, out + (.36 if kind == "pediment" else -.1), z + rise + .05)]
            uv = [((out + .36) / size, 0), (-.05 / size, 0), ((-back - .15) / size, length / size), ((out + .36) / size, length / size)]
            if e < 0:
                corners, uv = [corners[i] for i in (1, 0, 3, 2)], [uv[i] for i in (1, 0, 3, 2)]
            self.mesh.quad(self.tiles, corners, uv, self.ink["roof"])
        if self.near:
            self.crest(side.at(middle, out + .3, z + rise + .05), side.at(middle, -back, z + rise + .05))
        if kind == "pediment":
            inner = (s1 - s0) / 2 - .05
            face = Polygon([(middle - inner, z), (middle + inner, z), (middle, z + inner * slope)])
            material, colour = self.plaster, self.ink["walls"]
            self.mesh.area(material, face, lambda p: side.at(p[0], out - .12, p[1]), lambda p: (p[0] / 2, p[1] / 2), colour, normal=(*side.n, 0))
            lift = .28 * math.hypot(1, slope) - .1
            self.rim("coping", side, [(middle + half, z + lift - .28), (middle, z + rise + lift), (middle - half, z + lift - .28)], out + .26, back=.4)
            if inner > 2.6:
                scale = min(1.3, inner * slope / 2.1)
                self.part("relief", side, middle, z + .12, out - .12, scale)

    # --- roofs -------------------------------------------------------------------------------------------------------------------
    def roof(self):
        r = self.r["roof"]
        line, yards = self.eaves_line()
        courts = [Outline(y.points, y.walls) for y in yards]
        deepest = geo.roof_depth(line, courts)
        pitch = min(r["pitch"], max(17, math.degrees(math.atan(HIGHEST_ROOF / deepest))))
        self.slope, self.ridge = math.tan(math.radians(pitch)), self.top
        if r["shape"] == "parapet" or r["shape"] == "mansard" and deepest < 3:
            self.parapet_roof(line, courts)
            return
        if r["shape"] == "mansard":
            self.mansard(line, courts)
            return
        over = r["overhang"]
        ends = geo.gable_ends(line, courts)
        wanted, main = self.r["gable"], self.entrance(line)
        shaped = {}                                       # wall key: shape of its gable
        for a, b, w in line.edges():
            if w.key in ends and (w.shared or (r["shape"] == "gable" and not (w.role == "front" and wanted == "none"))):
                shaped[w.key] = "plain"
        if wanted != "none" and main.wall.key in ends:
            shaped[main.wall.key] = wanted
        for one in list(shaped):                          # two gables cannot share a corner
            keys = [w.key for w in line.walls]
            if shaped.get(one) == "plain" and any(shaped.get(keys[(keys.index(one) + k) % len(keys)]) for k in (-1, 1)):
                del shaped[one]
        cuts, middle_gable = [], None
        if wanted != "none" and main.wall.key not in shaped and main.long > 6 and not self.columns_out:
            wide = min(max(main.long * .3, 4.2), 7.5)
            middle_gable = (main.long / 2 - wide / 2, main.long / 2 + wide / 2)
            cuts.append((main.wall.key, *middle_gable))
        if self.columns_out and self.r["portico"]["floors"] >= len(self.z) - 1:
            cuts.append((main.wall.key, *self.gap(main)))

        spread = lambda w: 0 if w.shared else .2 if w.key in shaped else -over
        edge = line.inset(spread)
        holes = [c.inset(lambda w: -over * .7) for c in courts]
        keys = [w.key for w in edge.walls]
        faces, flat = geo.roof(edge, holes, HIGHEST_ROOF / self.slope if deepest * self.slope > HIGHEST_ROOF + .2 else None, [keys.index(k) for k in shaped])
        base = self.top - over * self.slope + .1
        size, steep = SIZES[self.tiles], math.hypot(1, self.slope)
        gone = None
        if cuts:                                          # let a middle gable or a portico through the eaves
            gone = unary_union([Polygon([main.at(s, t, 0)[:2] for s, t in ((s0, over + .1), (s1, over + .1), (s1, -.12), (s0, -.12))]) for _, s0, s1 in cuts])
        for f in faces:
            area = f.area.difference(gone) if gone else f.area
            shade = 1 - .06 * self.dice(f"roof.{f.wall.key}").random()
            self.mesh.area(self.tiles, area, lambda p: (*p, base + f.rise(p) * self.slope), lambda p: (dot(sub(p, f.a), f.d) / size, f.rise(p) * steep / size), self.ink["roof"] * shade)
            self.ridge = max(self.ridge, base + max(f.rise(p) for g in getattr(f.area, "geoms", [f.area]) for p in g.exterior.coords) * self.slope)
        if flat is not None:
            self.floor(flat, self.ridge - .02, "plaster-worn", WHITE * .5)
        crests = geo.crests(faces)
        if self.near:
            for p, q, f, _ in crests:
                self.crest((*p, base + f.rise(p) * self.slope), (*q, base + f.rise(q) * self.slope))
        for outline, reach in ((line, over), *((c, over * .7) for c in courts)):
            for path, closed in self.runs(outline, lambda w: not w.shared and w.key not in shaped, cuts):
                if reach > .05:
                    drop = reach * self.slope
                    self.soffit(path, closed, reach, drop)
                    self.run("fascia", path, self.top - drop - .1, closed, out=reach - .02, colour=self.ink["trim"])
        for a, b, w in line.edges():
            if w.key in shaped:
                self.gable_wall(Side(a, b, w), 0, Side(a, b, w).long, self.top, shaped[w.key], self.slope, over)
        if middle_gable:
            s0, s1 = middle_gable
            pitch = math.degrees(math.atan(self.slope))
            self.gable_wall(main, s0, s1, self.top, wanted, self.slope, over, out=.06)
            self.cross_roof(main, s0 + .1, s1 - .1, self.top, 0, pitch, "gable")
        self.vents(crests, base)
        if r["lantern"]:
            self.lantern(crests, base)

    def lantern(self, crests, base):
        """A raised strip along the longest ridge, open at its sides, with a small roof of its own."""
        level = [(p, q, f) for p, q, f, g in crests if abs(f.rise(p) - f.rise(q)) < .05 and math.dist(p, q) > 6]
        if not level:
            return
        p, q, f = max(level, key=lambda c: math.dist(c[0], c[1]))
        side, z, half, size = Side(p, q), base + f.rise(p) * self.slope, .8, SIZES[self.tiles]
        s0, s1, top = 1.4, side.long - 1.4, z + .62
        self.block(side, s0, s1, -half, half, z - half * self.slope - .1, top, "lead", self.ink["joinery"] * .8, "bt")
        for e in (-1, 1):
            corners = [side.at(s, t, h) for s, t, h in ((s0 - .25, e * (half + .25), top - .05), (s1 + .25, e * (half + .25), top - .05), (s1 + .25, 0, top + .5), (s0 - .25, 0, top + .5))]
            uv = [(s0 / size, 0), (s1 / size, 0), (s1 / size, 1.2 / size), (s0 / size, 1.2 / size)]
            order = (0, 1, 2, 3) if e > 0 else (1, 0, 3, 2)
            self.mesh.quad(self.tiles, [corners[i] for i in order], [uv[i] for i in order], self.ink["roof"] * .92)
        for s in (s0, s1):                                # its two small gables
            way = [side.at(s, half, top), side.at(s, 0, top + .44), side.at(s, -half, top)]
            way = way if s == s0 else way[::-1]
            out = np.array((*side.d, 0)) * (-1 if s == s0 else 1)
            self.mesh.add("lead", way, [out] * 3, [(0, 0), (.4, .2), (.8, 0)], self.ink["joinery"] * .8, [[0, 1, 2]])

    def mansard(self, line, courts):
        """A steep storey of slates with dormers, and a flat lead roof on top behind an iron cresting."""
        rise, slope = 3.3, math.tan(math.radians(72))
        edge, holes = line.inset(lambda w: .1 if w.shared else -.12), [c.inset(lambda w: -.12) for c in courts]
        base = self.top + .05
        faces, flat = geo.roof(edge, holes, rise / slope)
        size, steep = SIZES[self.tiles], math.hypot(1, slope)
        for f in faces:
            self.mesh.area(self.tiles, f.area, lambda p: (*p, base + f.rise(p) * slope), lambda p: (dot(sub(p, f.a), f.d) / size, f.rise(p) * steep / size), self.ink["roof"])
        self.slope, self.ridge = slope, base + rise
        for part in getattr(flat, "geoms", [flat]) if flat is not None else ():
            self.floor(part, self.ridge, "lead", WHITE * .55)
            for loop in (part.exterior, *part.interiors):
                corners = list(loop.coords)[:-1]
                for p, q in zip(corners, corners[1:] + corners[:1]):
                    if self.near and math.dist(p, q) > .6:
                        self.strip("railing-iron", Side(p, q), 0, math.dist(p, q), 0, self.ridge - .1, WHITE * .5)
                        self.run("rail", [p, q], self.ridge - .1)
        for outline in (line, *courts):
            for a, b, w in outline.edges():
                side = Side(a, b, w)
                middles, width = self.bays(side, w)
                if w.shared or not middles:
                    continue
                every = 1 if width > 3.4 or w.role == "court" else 2
                for s in middles[(len(middles) // 2) % every::every]:
                    if 1.6 < s < side.long - 1.6:
                        self.part("dormer", side, s, self.top + .12, -.12, .95)

    def lathe(self, material, x, y, profile, colour, sides=16, seams=0, start=0.0):
        """A shape turned around (x, y): [(radius, height)] from the bottom up. seams: how often the picture goes round."""
        size, around = SIZES.get(material, 1), np.linspace(0, math.tau, sides + 1) + start
        turns = seams or max(1, round(math.tau * max(r for r, _ in profile) / size))
        ring, leans, gone = np.column_stack([np.cos(around), np.sin(around)]), [], 0
        pairs = [(p, q) for p, q in zip(profile, profile[1:]) if math.dist(p, q) > 1e-6]
        for (r0, z0), (r1, z1) in pairs:
            long = math.hypot(r1 - r0, z1 - z0)
            leans.append(((z1 - z0) / long, (r0 - r1) / long))
        for k, ((r0, z0), (r1, z1)) in enumerate(pairs):
            far = gone + math.hypot(r1 - r0, z1 - z0)
            ends = []
            for other in (k - 1, k + 1):                  # round over gentle bends, keep sharp ones
                n = leans[k]
                if 0 <= other < len(leans) and dot(n, leans[other]) > .8:
                    n = (n[0] + leans[other][0], n[1] + leans[other][1])
                ends.append((n[0] / math.hypot(*n), n[1] / math.hypot(*n)))
            at = np.vstack([np.column_stack([ring * r + (x, y), np.full(sides + 1, z)]) for r, z in ((r0, z0), (r1, z1))])
            normal = np.vstack([np.column_stack([ring * n[0], np.full(sides + 1, n[1])]) for n in ends]) if sides > 8 else None
            u = np.linspace(0, turns, sides + 1)
            uv = np.vstack([np.column_stack([u, np.full(sides + 1, v / size)]) for v in (gone, far)])
            one = np.arange(sides)
            index = np.vstack([np.column_stack([one, one + 1, one + sides + 2]), np.column_stack([one, one + sides + 2, one + sides + 1])])
            index = index[[r > 1e-4 for r in [r0] * sides + [r1] * sides]]       # none where it ends in a point
            if normal is None:                            # few sides: show the edges
                for i in range(sides):
                    self.mesh.quad(material, [at[i], at[i + 1], at[i + sides + 2], at[i + sides + 1]], [uv[i], uv[i + 1], uv[i + sides + 2], uv[i + sides + 1]], colour)
            else:
                self.mesh.add(material, at, normal, uv, colour, index)
            gone = far

    def dome(self, x, y, z, radius, height=None, colour="#7fa393", sides=None, ribs=True, finial=1.0, material="lead"):
        """A dome on a low ring, with a spike."""
        height, sides, colour = height or radius * 1.05, sides or (24 if self.near else 12), linear(colour)
        steps = 7 if self.near else 4
        self.lathe(material, x, y, [(radius * math.cos(math.pi / 2 * i / steps), z + height * math.sin(math.pi / 2 * i / steps)) for i in range(steps)] + [(radius * .07, z + height)], colour, sides)
        if finial:
            self.part("finial", Side((x, y), (x + 1, y)), 0, z + height - .1, 0, finial)

    def spire(self, x, y, z, radius, height, colour=None, sides=8, finial=.8, material="roof-slate"):
        """A pointed roof that flares a little at its foot."""
        self.lathe(material, x, y, [(radius * 1.12, z), (radius * .82, z + height * .14), (radius * .03, z + height)], self.ink["roof"] if colour is None else colour, sides, start=math.pi / sides)
        if finial:
            self.part("finial", Side((x, y), (x + 1, y)), 0, z + height - .15, 0, finial)

    def turret(self, x, y, radius, floors, hidden=None, kind="dome", start=0.0, colour="#7fa393", window="window-arch", rise=None):
        """Eight walls around (x, y), with windows where they stand free of `hidden`. floors: heights from the ground up."""
        corner = [(x + radius * math.cos(start + math.tau * (k + .5) / 8), y + radius * math.sin(start + math.tau * (k + .5) / 8)) for k in range(8)]
        for i, (z0, z1) in enumerate(zip(floors, floors[1:])):
            top = i == len(floors) - 2
            for k in range(8):
                side = Side(corner[k], corner[(k + 1) % 8], Wall(key=f"turret{k}"))
                middle = side.at(side.long / 2, .05, 0)[:2]
                if not top and hidden is not None and hidden.contains(Point(middle)):
                    continue
                material, paint = self.surface(i == 0)
                scale = min(1.0, (side.long - .25) / PARTS[window]["width"], (z1 - z0 - .9) / (PARTS[window]["opening"][1] + PARTS[window]["top"]))
                holes, sill = [], z0 + min(.9, (z1 - z0) * .2)
                if scale > .45:
                    w, h, head = PARTS[window]["opening"]
                    holes.append((side.long / 2, sill, w * scale, h * scale, head))
                    self.part(window, side, side.long / 2, sill, scale=scale)
                self.wall(side, z0, z1, holes, material, paint)
            if not top:
                self.run("string", corner, z1 - .12, True)
        z = floors[-1]
        self.run("cornice", corner, z - .62, True)
        self.lathe("lead", x, y, [(radius + .35, z + .04), (radius * .9, z + .22)], WHITE * .6, 8, start=start + math.pi / 8)
        if kind == "spire":
            self.spire(x, y, z + .1, radius * .97, rise or radius * 2.5)
        else:
            self.lathe(self.plaster, x, y, [(radius * .86, z + .1), (radius * .86, z + .7), (radius * .95, z + .78)], self.ink["trim"], 16 if self.near else 8, start=start + math.pi / 8)
            self.dome(x, y, z + .75, radius * .9, rise or radius * 1.15, colour, finial=.9)

    def turrets(self):
        kind = self.r["turrets"]
        if kind == "none":
            return
        line, n = self.site, len(self.site)
        body, radius = line.polygon(), 2.1 + .22 * (len(self.z) - 1)
        for k in range(n):
            one, two = Side(*line.edge(k - 1), line.walls[k - 1]), Side(*line.edge(k), line.walls[k])
            if geo.cross(one.d, two.d) < .7 or "front" not in (one.wall.role, two.wall.role) or one.wall.shared or two.wall.shared or min(one.long, two.long) < radius * 3.2:
                continue
            inwards = unit((0, 0), (-one.n[0] - two.n[0], -one.n[1] - two.n[1]))
            x, y = along(line.points[k], inwards, radius * .78)
            floors = [0, *self.z[1:], self.top + (3.5 if self.r["roof"]["shape"] == "mansard" else 2.9)]
            self.turret(x, y, radius, floors, body, kind, math.atan2(two.d[1], two.d[0]))

    # --- platforms --------------------------------------------------------------------------------------------------------------------
    def canopy(self):
        """Open roofs side by side on rows of iron columns, along the longer way of the outline."""
        wide, deep = self.size
        long, across, turn = (wide, deep, False) if wide >= deep else (deep, wide, True)
        spot = lambda s, t: (t, -s) if turn else (s, t)   # s along the ridge, t across
        spans = max(1, round(across / 11))
        each, slope, top, size = across / spans, math.tan(math.radians(self.r["roof"]["pitch"])), self.top, SIZES[self.tiles]
        self.slope, rise = slope, each / 2 * slope
        for k in range(spans):
            t0 = -across / 2 + k * each
            for a, b, flip in ((t0, t0 + each / 2, False), (t0 + each, t0 + each / 2, True)):
                share = .72                               # the top of each slope is glass
                mid, length = a + (b - a) * share, math.hypot(each / 2, rise)
                for material, p, q, u, v, paint in ((self.tiles, a, mid, 0, share, self.ink["roof"]), ("glazing", mid, b, share, 1, WHITE)):
                    lift = lambda t: top + abs(t - a) * slope
                    s0, s1 = (-long / 2, long / 2) if not flip else (long / 2, -long / 2)
                    corners = [(*spot(s0, p), lift(p)), (*spot(s1, p), lift(p)), (*spot(s1, q), lift(q)), (*spot(s0, q), lift(q))]
                    scale = SIZES[material]
                    uv = [(s0 / scale, u * length / scale), (s1 / scale, u * length / scale), (s1 / scale, v * length / scale), (s0 / scale, v * length / scale)]
                    self.mesh.quad(material, corners, uv, paint)
                    self.mesh.quad("lead", [(x, y, z - .05) for x, y, z in corners[::-1]], uv[::-1], WHITE * .5)
            for s, way in ((-long / 2, -1), (long / 2, 1)):       # a glazed gable at each end
                ends = [spot(s, t0), spot(s, t0 + each)]
                outwards = (sub(spot(1, 0), spot(0, 0))[0] * way, sub(spot(1, 0), spot(0, 0))[1] * way)
                side = Side(*ends)
                side = side if dot(side.n, outwards) > 0 else Side(*ends[::-1])
                face = Polygon([(0, top), (each, top), (each / 2, top + rise)])
                self.mesh.area("glazing", face, lambda p: side.at(p[0], .01, p[1]), lambda p: (p[0] / 2, p[1] / 2), WHITE, normal=(*side.n, 0))
                self.block(side, 0, each, -.12, .1, top - .35, top + .05, "lead", self.ink["joinery"], "k")
        count = max(2, round((long - 1) / 6.2) + 1)
        line = Side(spot(-long / 2, 0), spot(long / 2, 0))
        way = 1 if dot(line.n, sub(spot(0, 1), spot(0, 0))) > 0 else -1
        for k in range(spans + 1):
            t = way * (-across / 2 + k * each + (.5 if k == 0 else -.5 if k == spans else 0))
            self.block(line, 0, long, t - .1, t + .1, top - .32, top, "lead", self.ink["joinery"])
            if k in (0, spans):
                edge = [line.at(s, t, 0)[:2] for s in (0, long)]
                self.strip("valance", Side(*(edge if (t > 0) else edge[::-1])), 0, long, 0, top - .72)
            for i in range(count):
                self.part("column-iron", line, .5 + (long - 1) * i / (count - 1), 0, t, 1, top - .3)
        self.ridge = top + rise

    def soffit(self, path, closed, reach, drop):
        if not self.near:
            return
        moves, count, v, gone = offsets(path, closed), len(path), TRIMS["eaves"]["v"], 0
        at = lambda i, t, z: (path[i % count][0] + moves[i % count][0] * t, path[i % count][1] + moves[i % count][1] * t, z)
        for i in range(count if closed else count - 1):
            far = gone + math.dist(path[i], path[(i + 1) % count])
            self.mesh.quad("trim", [at(i, 0, self.top), at(i + 1, 0, self.top), at(i + 1, reach, self.top - drop), at(i, reach, self.top - drop)],
                           [(gone / 4, v[0]), (far / 4, v[0]), (far / 4, v[0] + (v[1] - v[0]) * min(1, reach / .6)), (gone / 4, v[0] + (v[1] - v[0]) * min(1, reach / .6))], WHITE * .8)
            gone = far

    def crest(self, p, q):
        """Ridge tiles from p to q, which may slope."""
        p, q = np.array(p, float), np.array(q, float)
        d = q - p
        long = np.linalg.norm(d)
        if long < .3:
            return
        d /= long
        r = np.array([d[1], -d[0], 0]) / math.hypot(d[0], d[1])
        up, t = np.cross(r, d), TRIMS["ridge"]
        for (o0, h0), (o1, h1), v0, v1 in zip(t["profile"], t["profile"][1:], t["v"], t["v"][1:]):
            low, high = r * o0 + up * h0, r * o1 + up * h1
            clay = self.tiles in ("roof-round", "roof-flat")                 # slate and iron have a strip of lead instead
            self.mesh.quad("trim" if clay else "lead", [p + low, q + low, q + high, p + high], [(0, v0), (long / 4, v0), (long / 4, v1), (0, v1)], self.ink["roof"] * (1 if clay else .45))

    def vents(self, crests, base):
        level = [(p, q, f) for p, q, f, g in crests if abs(f.rise(p) - f.rise(q)) < .05 and math.dist(p, q) > 2.5]
        if not self.r["roof"]["vents"] or not level:
            return
        p, q, f = max(level, key=lambda c: math.dist(c[0], c[1]))
        side, count = Side(p, q), min(self.r["roof"]["vents"], int(math.dist(p, q) // 2.4))
        for i in range(count):
            self.part("vent", side, side.long * (i + .5) / count, base + f.rise(p) * self.slope - .25)

    def parapet_roof(self, line, courts):
        """A low roof behind a parapet, mostly out of sight."""
        slope = self.slope = math.tan(math.radians(17))
        edge = line.inset(lambda w: .4)
        holes = [c.inset(lambda w: .4) for c in courts]
        limit = 2.6 / slope
        faces, flat = geo.roof(edge, holes, limit if geo.roof_depth(edge, holes) > limit + .3 else None)
        base, size, steep = self.top - .15, SIZES[self.tiles], math.hypot(1, slope)
        for f in faces:
            self.mesh.area(self.tiles, f.area, lambda p: (*p, base + f.rise(p) * slope), lambda p: (dot(sub(p, f.a), f.d) / size, f.rise(p) * steep / size), self.ink["roof"])
            self.ridge = max(self.ridge, base + max(f.rise(p) for g in getattr(f.area, "geoms", [f.area]) for p in g.exterior.coords) * slope)
        if flat is not None:
            self.floor(flat, self.ridge - .02, "plaster-worn", WHITE * .5)
        if self.near:
            for p, q, f, _ in geo.crests(faces):
                self.crest((*p, base + f.rise(p) * slope), (*q, base + f.rise(q) * slope))
        self.vents(geo.crests(faces), base)
        kind, z = self.r["parapet"], self.top
        for outline in (line, *courts):
            for a, b, w in outline.edges():
                side = Side(a, b, w)
                if side.long < .3:
                    continue
                solid = kind["kind"] == "solid" or w.shared or w.role == "rear" or side.long < 2
                middles, width = self.bays(side, w)
                stops = [.22] + ([s + width / 2 for s in middles[:-1]] if width > 2 else []) + [side.long - .22]
                material, colour = (self.plaster, self.ink["walls"]) if solid else (self.plaster, self.ink["trim"])
                if solid:
                    self.block(side, 0, side.long, -.3, 0, z, z + .8, material, colour, "bt")
                else:
                    self.block(side, 0, side.long, -.3, 0, z, z + .2, material, colour, "b")
                    for p, q in zip(stops, stops[1:]):
                        self.strip("balustrade", side, p + .2, q - .2, -.15, z + .2)
                self.run("rail", [side.at(0, -.15, 0)[:2], side.at(side.long, -.15, 0)[:2]], z + .8)
                if w.shared:
                    continue
                for s in stops if self.near or not solid else []:
                    self.block(side, s - .22, s + .22, -.34, .05, z, z + .84, self.plaster, self.ink["trim"], "bt")
                    if self.near:
                        self.block(side, s - .28, s + .28, -.4, .11, z + .84, z + 1.0, self.plaster, self.ink["trim"])
                        if kind["urns"] and w.role == "front":
                            self.part("urn", side, s, z + 1.0, -.15, .95)
                if w.main and kind["panel"] and not (self.columns_out and self.r["portico"]["floors"] >= len(self.z) - 1):
                    half = min(side.long * .24, 2.4)
                    m = side.long / 2
                    self.block(side, m - half, m + half, -.34, .06, z, z + 1.35, self.plaster, self.ink["walls"], "b")
                    self.rim("coping", side, [(m + half + .1, z + 1.3), (m + half * .7, z + 1.42), (m, z + 1.75), (m - half * .7, z + 1.42), (m - half - .1, z + 1.3)], .06, back=.45)
                    top = Polygon([(m + half, z + 1.2), (m + half * .7, z + 1.4), (m, z + 1.72), (m - half * .7, z + 1.4), (m - half, z + 1.2)])
                    for t, flip in ((.06, False), (-.34, True)):
                        self.mesh.area(self.plaster, top, lambda p: side.at(p[0], t, p[1]), lambda p: (p[0] / 2, p[1] / 2), self.ink["walls"], flip=flip)
                    if half > 1.2:
                        self.part("relief", side, m, z + .3, .06, min(1, half / 1.6))

    # --- gables --------------------------------------------------------------------------------------------------------------------------
    def gable_shape(self, kind, half, rise):
        """Right-hand edge of a gable from the eaves up, for a roof that rises so high over half the width."""
        n = 9 if self.near else 3

        def quarter(x0, z0, x1, z1, hollow):
            """Quarter of an ellipse from (x0, z0) in and up to (x1, z1)."""
            turn = [math.pi / 2 * i / n for i in range(n + 1)]
            if hollow:
                return [(x1 + (x0 - x1) * (1 - math.sin(u)), z0 + (z1 - z0) * (1 - math.cos(u))) for u in turn]
            return [(x1 + (x0 - x1) * math.cos(u), z0 + (z1 - z0) * math.sin(u)) for u in turn]

        w, h = half, max(rise, half * .62)
        if kind == "stepped":
            count = max(3, round(half / .75))
            out = []
            for i in range(count):
                x, z = w * (1 - i / count), (h + .5) * (i + 1) / count + .15
                out += [(x, z - (h + .5) / count if i else 0), (x, z)]
            return [(x + .05, z) for x, z in out]
        if kind == "scrolled":
            return [(w, 0), (w, h * .18), (w * .9, h * .18), *quarter(w * .9, h * .18, w * .55, h * .62, True), (w * .5, h * .62), *quarter(w * .5, h * .66, w * .26, h * 1.0, False),
                    (w * .26, h * 1.08), *quarter(w * .3, h * 1.1, 0, h * 1.32, False)]
        if kind == "bell":
            return [(w, 0), (w, h * .12), *quarter(w * .96, h * .12, w * .42, h * .95, True), (w * .42, h * 1.05), (0, h * 1.32)]
        lift = .32 * math.hypot(1, rise / half)
        return [(w, 0), (w, lift), (0, rise + lift)]

    def gable_wall(self, side, s0, s1, z, kind, slope, over, out=0.0):
        """The upright end of a roof, with a moulded edge that stands above the tiles."""
        middle, half = (s0 + s1) / 2, (s1 - s0) / 2
        rise = half * slope
        right = [(x, h) for x, h in self.gable_shape(kind, half, rise)]
        cover = Polygon([(-half, 0), (half, 0), (half, .16), (0, rise + .3), (-half, .16)])     # nowhere below the tiles
        shape = Polygon(right + [(-x, h) for x, h in right[::-1] if x > 1e-6]).buffer(0).union(cover)
        shape = max(getattr(shape, "geoms", [shape]), key=lambda g: g.area)
        ring = geo.ring(shape.simplify(.004 if self.near else .06).exterior.coords)
        start = min(range(len(ring)), key=lambda i: math.dist(ring[i], (half, 0)))
        ring = ring[start:] + ring[:start]
        end = min(range(len(ring)), key=lambda i: math.dist(ring[i], (-half, 0)))
        path = [(middle + x, z + h) for x, h in ring[:end + 1]]
        material, colour = self.surface()
        size, thick = SIZES[material], .4
        face = Polygon([(middle + x, z + h) for x, h in ring])
        holes, spot = [], None
        high = max(h for _, h in ring)
        if not side.wall.shared and half > 1.9 and kind != "plain" or (half > 3 and not side.wall.shared):
            hatch = self.r["type"] == "shophouse" and kind != "plain" and high > 2.9
            name = "hatch" if hatch else "oculus"
            fit = min(1.3, high * (.42 if hatch else .3) / PARTS[name]["height"])
            if fit > .6:
                spot = (name, fit, z + high * (.16 if hatch else .34))
        if spot and self.near and PARTS[spot[0]].get("opening"):
            name, fit, foot = spot
            w, h, head = PARTS[name]["opening"]
            if head == "circle":
                holes.append(Polygon([(middle + w / 2 * fit * math.cos(math.tau * i / 16), foot + (PARTS[name]["height"] - .1) / 2 * fit + w / 2 * fit * math.sin(math.tau * i / 16)) for i in range(16)]))
            else:
                holes.append(rectangle(middle - w / 2 * fit, foot, middle + w / 2 * fit, foot + h * fit))
        front = face.difference(unary_union(holes)) if holes else face
        self.mesh.area(material, front, lambda p: side.at(p[0], out, p[1]), lambda p: (p[0] / size, p[1] / size), colour, normal=(*side.n, 0))
        self.mesh.area(self.plaster, face, lambda p: side.at(p[0], out - thick, p[1]), lambda p: (p[0] / 2, p[1] / 2), self.ink["walls"] * .8, flip=True, normal=(-side.n[0], -side.n[1], 0))
        self.rim("coping", side, path, out, back=thick)
        if spot:
            self.part(spot[0], side, middle, spot[2], out, spot[1])
        if not self.near:
            return
        if self.wear > .2:
            self.gable_stain(side, path, out, z)
        if kind in ("scrolled", "bell") and not side.wall.shared:
            self.run("string", [side.at(s0, out, 0)[:2], side.at(s1, out, 0)[:2]], z - .12)
            self.part("urn" if half > 3 else "ball", side, middle, z + high - .03, out - thick / 2, .9 if half > 3 else 1)
            if kind == "scrolled" and half > 2.6:
                h = max(rise, half * .62)
                for e in (-1, 1):
                    self.part("scroll", side, middle + e * half * .8, z + h * .2, out, h / 5.5 + .25)
                    self.part("ball", side, middle + e * half * .95, z + h * .18, out - thick / 2, 1)
        if kind == "stepped" and not side.wall.shared:
            self.run("string", [side.at(s0, out, 0)[:2], side.at(s1, out, 0)[:2]], z - .12)
            self.part("ball", side, middle, z + high, out - thick / 2, 1)

    def gable_stain(self, side, path, t, z):
        """Rain runs below the edge."""
        long, gone = .5 + .7 * self.wear, 0
        moves = offsets(path, False)
        for i in range(len(path) - 1):
            p, q = [(path[k][0] - moves[k][0] * .27, path[k][1] - moves[k][1] * .27) for k in (i, i + 1)]
            far = gone + math.dist(p, q)
            if abs(p[0] - q[0]) > .02 and p[0] > q[0]:
                corners = [side.at(q[0], t + .012, max(z, q[1] - long)), side.at(p[0], t + .012, max(z, p[1] - long)), side.at(p[0], t + .012, p[1]), side.at(q[0], t + .012, q[1])]
                self.mesh.quad("stain-run", corners, [(q[0] / 2, .1), (p[0] / 2, .1), (p[0] / 2, .95), (q[0] / 2, .95)], np.array([[1, 1, 1, 0]] * 2 + [[1, 1, 1, self.wear]] * 2))
            gone = far

    # --- tower ------------------------------------------------------------------------------------------------------------------------------
    def tower(self):
        """A belfry above the entrance, on a plain drum or on a square tower with clocks."""
        kind = self.r["tower"]
        side = self.entrance(self.eaves_line()[0])
        if kind == "none" or side.long < 8 or self.size[1] < 9:
            return
        half = 1.95 if kind == "clock" else 1.55
        m, back = side.long / 2, -half - (.8 if self.r["roof"]["shape"] == "parapet" else 1.2)
        inside = Polygon([side.at(m + a * half, back + b * half, 0)[:2] for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
        if not Polygon(self.eaves_line()[0].points, [y.points for y in self.eaves_line()[1]]).contains(inside):
            return
        z0, z1 = self.top - .2, (self.ridge + 3.6 if kind == "clock" else self.ridge + .5)
        square = [side.at(m + a * half, back + b * half, 0)[:2] for a, b in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
        material, colour = self.plaster, self.ink["walls"]
        for i in range(4):
            face = Side(square[i], square[(i + 1) % 4], Wall(key=f"t{i}"))
            self.wall(face, z0, z1, [], material, colour)
            if self.near:
                self.stains(face, max(z0, z1 - 3), z1, [], False)
            if kind == "clock":
                self.quoins(face, 0, 1, z0, z1 - .5)
                self.quoins(face, face.long, -1, z0, z1 - .5)
                self.part("clock", face, half, z1 - 2.95, .01, 1.05)
        if kind == "clock":
            self.run("string", square, z1 - 3.45, True)
        self.run("cornice", square, z1 - .62, True)
        self.floor(Polygon([side.at(m + a * (half + .02), back + b * (half + .02), 0)[:2] for a, b in ((-1, 1), (1, 1), (1, -1), (-1, -1))]), z1 + .02, self.plaster, self.ink["trim"] * .9)
        if self.near:
            self.part("cupola", side, m, z1, back, half / 1.62)
        else:
            self.far_cupola(side, m, back, z1, half / 1.62)

    def far_cupola(self, side, m, back, z, scale):
        """Six sides, each with the whole picture on it."""
        uv = np.array(PARTS["cupola"]["card"]["plain"]["uv"])
        at = np.array(PARTS["cupola"]["card"]["plain"]["at"])
        corner = lambda x, h: uv[np.argmin(np.abs(at[:, 0] - x) + np.abs(at[:, 2] - h))]
        a, b, d = corner(-1.6, 0), corner(1.6, 0), corner(-1.6, 6.4)
        place = lambda x, h: a + (b - a) * (x + 1.6) / 3.2 + (d - a) * h / 6.4
        rings = [(1.45, .0), (1.45, .6), (1.15, .65), (1.15, 2.95), (1.45, 3.1), (1.2, 4.1), (.6, 4.8), (.2, 5.1), (.05, 6.3)]
        for i in range(6):
            t = [math.tau * (i + k) / 6 for k in (0, 1)]
            for (r0, h0), (r1, h1) in zip(rings, rings[1:]):
                spot = lambda r, h, u: side.at(m + r * scale * math.cos(u), back - r * scale * math.sin(u), z + h * scale)
                self.mesh.quad("kit", [spot(r0, h0, t[0]), spot(r0, h0, t[1]), spot(r1, h1, t[1]), spot(r1, h1, t[0])],
                               [place(-r0 * .5, h0), place(r0 * .5, h0), place(r1 * .5, h1), place(-r1 * .5, h1)], WHITE)


def facts(b):
    """What a game needs to know about the model without opening it."""
    low, high = b.mesh.bounds()
    return {"name": b.r["name"], "type": b.r["type"], "style": b.r["style"], "seed": b.r["seed"], "condition": b.r["condition"], "level": b.level,
            "size": [round(s, 2) for s in b.size], "top": round(float(high[2]), 2), "triangles": b.mesh.triangle_count(),
            **({"place": b.r["place"]} if "place" in b.r else {}), **({"source": b.r["plan"]["source"]} if "source" in b.r["plan"] else {}),
            "footprint": [[round(c, 2) for c in p] for p in b.plot.points]}

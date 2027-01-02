"""Weathers a building with rain.

Drops fall on the model, run down its surfaces, cling to edges, drip and splash. On the way they take up dust and
rust and leave them behind. What they leave is painted into pictures, which the materials lay over their own colours:
red is dirt, green is damp (where moss grows), blue is rust.

The traces are kept as well, to look at. Everything is in metres. Runs inside Blender, which finds what the drops hit."""
import math
import time

import bpy
import numpy as np

SIZE = 4096                                                   # pixels along one picture
LAYER = "weather"                                             # the UV layer: every surface has its own place in the pictures
STEP = .03                                                    # how far a drop runs before it looks where it is
LIFT = .006                                                   # how far above the surface it looks from


def unwrap(groups):
    """Gives every surface its own place. Each group of objects gets a picture, next to the one before it."""
    for i, names in enumerate(groups):
        objects = [bpy.data.objects[n] for n in names]
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        for o in objects:
            o.hide_set(False)
            o.select_set(True)
            o.data.uv_layers.active = o.data.uv_layers.get(LAYER) or o.data.uv_layers.new(name=LAYER)
        bpy.context.view_layer.objects.active = objects[0]
        runs = [_runs(o.data) for o in objects]
        ring = any(len(set(r)) > 1 and max(o.dimensions) > 20 and "moulding" in o.name for o, r in zip(objects, runs))
        for run in (0, 1, 2) if ring else (None,):            # a moulding round the building would be one huge ring: cut it at the corners
            for o, r in zip(objects, runs):
                o.data.polygons.foreach_set("select", np.ones(len(r), bool) if run is None else r == run)
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.context.tool_settings.mesh_select_mode = (False, False, True)
            bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=.0006, margin_method="ADD", area_weight=0, correct_aspect=False)
            bpy.ops.object.mode_set(mode="OBJECT")
        if ring:
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.select_all(action="SELECT")
            bpy.ops.uv.average_islands_scale()
            bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="ADD", margin=.0006, shape_method="AABB")
            bpy.ops.object.mode_set(mode="OBJECT")
        for o in objects:
            layer = o.data.uv_layers[LAYER].uv
            uv = np.empty(len(layer) * 2, np.float32)
            layer.foreach_get("vector", uv)
            uv = uv.reshape(-1, 2) * .998 + .001
            uv[:, 0] += i
            layer.foreach_set("vector", uv.ravel())
            o.data.uv_layers.active = o.data.uv_layers["metres"]
            o.select_set(False)


def _runs(mesh):
    """Which way the longest edge of each face goes: along x (0), along y (1) or neither (2)."""
    co, at, first, many = (np.empty(n, t) for n, t in ((len(mesh.vertices) * 3, np.float32), (len(mesh.loops), np.int32), (len(mesh.polygons), np.int32), (len(mesh.polygons), np.int32)))
    mesh.vertices.foreach_get("co", co)
    mesh.loops.foreach_get("vertex_index", at)
    mesh.polygons.foreach_get("loop_start", first)
    mesh.polygons.foreach_get("loop_total", many)
    loop = np.arange(len(at))
    after = loop + 1
    after[first + many - 1] = first
    edge = np.abs(co.reshape(-1, 3)[at[after]] - co.reshape(-1, 3)[at])
    longest = np.maximum.reduceat(edge, first)
    return np.where(longest[:, 0] > 3 * longest[:, 1], 0, np.where(longest[:, 1] > 3 * longest[:, 0], 1, 2))


def shape(groups):
    """A few numbers that change when the building does: pictures only fit the shape they were made for."""
    return [round(sum(p.area for p in bpy.data.objects[n].data.polygons), 1) for names in groups for n in names]


class Surface:
    """All objects as one bag of triangles, and the means to find what a ray hits."""

    def __init__(self, groups, others=()):
        corner, uv, kind, self.kinds = [], [], [], []
        for name in [n for names in groups for n in names] + list(others):
            o = bpy.data.objects[name]
            mesh = o.data
            mesh.calc_loop_triangles()
            tris = mesh.loop_triangles
            get = lambda what, wide, type_: (a := np.empty(len(tris) * wide, type_), tris.foreach_get(what, a))[0]
            co = np.empty(len(mesh.vertices) * 3, np.float32)
            mesh.vertices.foreach_get("co", co)
            corner.append(co.reshape(-1, 3)[get("vertices", 3, np.int32)].reshape(-1, 3, 3))
            if name in others:
                uv.append(np.full((len(tris), 3, 2), -1, np.float32))
            else:
                at = np.empty(len(mesh.loops) * 2, np.float32)
                mesh.uv_layers[LAYER].uv.foreach_get("vector", at)
                uv.append(at.reshape(-1, 2)[get("loops", 3, np.int32)].reshape(-1, 3, 2))
            names = [m.name for m in mesh.materials]
            self.kinds += [n for n in names if n not in self.kinds]
            kind.append(np.array([self.kinds.index(n) for n in names])[get("material_index", 1, np.int32)])
        self.corner, self.uv, self.kind = np.concatenate(corner), np.concatenate(uv), np.concatenate(kind)
        cross = np.cross(self.corner[:, 1] - self.corner[:, 0], self.corner[:, 2] - self.corner[:, 0])
        long = np.linalg.norm(cross, axis=1)
        self.normal, self.area = cross / np.maximum(long, 1e-12)[:, None], long / 2
        # where a point is in the picture, straight from where it is in space
        a, b = self.corner[:, 1] - self.corner[:, 0], self.corner[:, 2] - self.corner[:, 0]
        aa, ab, bb = (a * a).sum(1), (a * b).sum(1), (b * b).sum(1)
        under = np.maximum(aa * bb - ab * ab, 1e-16)[:, None]
        s, t = (bb[:, None] * a - ab[:, None] * b) / under, (aa[:, None] * b - ab[:, None] * a) / under
        du, dv = self.uv[:, 1] - self.uv[:, 0], self.uv[:, 2] - self.uv[:, 0]
        self.turn = np.stack([s * du[:, i:i + 1] + t * dv[:, i:i + 1] for i in (0, 1)], 1).astype(np.float32)
        self._tracer()

    def _tracer(self):
        mesh = bpy.data.meshes.new("Triangles")
        n = len(self.corner)
        mesh.vertices.add(n * 3)
        mesh.vertices.foreach_set("co", self.corner.ravel())
        mesh.loops.add(n * 3)
        mesh.loops.foreach_set("vertex_index", np.arange(n * 3, dtype=np.int32))
        mesh.polygons.add(n)
        mesh.polygons.foreach_set("loop_start", np.arange(0, n * 3, 3, dtype=np.int32))
        mesh.attributes.new("face", "INT", "FACE").data.foreach_set("value", np.arange(1, n + 1, dtype=np.int32))
        mesh.update()
        target = bpy.data.objects.new("Triangles", mesh)
        self.rays = bpy.data.objects.new("Rays", bpy.data.meshes.new("Rays"))
        for o in (target, self.rays):
            bpy.context.scene.collection.objects.link(o)
        tree = bpy.data.node_groups.new("Trace", "GeometryNodeTree")
        tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        new, link = tree.nodes.new, tree.links.new

        def named(name, type_):
            a = new("GeometryNodeInputNamedAttribute")
            a.data_type = type_
            a.inputs["Name"].default_value = name
            return a.outputs["Attribute"]
        cast, what = new("GeometryNodeRaycast"), new("GeometryNodeObjectInfo")
        cast.data_type, what.inputs["Object"].default_value = "INT", target
        cast.inputs["Interpolation"].default_value = "Nearest"
        link(what.outputs["Geometry"], cast.inputs["Target Geometry"])
        link(named("face", "INT"), cast.inputs["Attribute"])
        link(named("way", "FLOAT_VECTOR"), cast.inputs["Ray Direction"])
        link(named("reach", "FLOAT"), cast.inputs["Ray Length"])
        flow = new("NodeGroupInput").outputs[0]
        for name, type_, value in (("hit", "FLOAT_VECTOR", "Hit Position"), ("met", "INT", "Attribute")):
            keep = new("GeometryNodeStoreNamedAttribute")
            keep.data_type, keep.domain = type_, "POINT"
            keep.inputs["Name"].default_value = name
            link(flow, keep.inputs["Geometry"])
            link(cast.outputs[value], keep.inputs["Value"])
            flow = keep.outputs[0]
        link(flow, new("NodeGroupOutput").inputs[0])
        self.rays.modifiers.new("Trace", "NODES").node_group = tree

    def cast(self, start, way, reach):
        """The triangle that each ray hits (-1: none, -2: one from behind, so the ray is inside something), where, and its normal."""
        n, mesh = len(start), self.rays.data
        if not n:
            return np.empty(0, np.int32), np.empty((0, 3), np.float32), np.empty((0, 3))
        mesh.clear_geometry()
        mesh.vertices.add(n)
        mesh.vertices.foreach_set("co", np.asarray(start, np.float32).ravel())
        mesh.attributes.new("way", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", np.asarray(way, np.float32).ravel())
        mesh.attributes.new("reach", "FLOAT", "POINT").data.foreach_set("value", np.broadcast_to(np.float32(reach), n).copy())
        mesh.update_tag()
        out = self.rays.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.attributes
        face, hit = np.empty(n, np.int32), np.empty(n * 3, np.float32)
        out["met"].data.foreach_get("value", face)
        out["hit"].data.foreach_get("vector", hit)
        face -= 1
        out = self.normal[face]
        face[(face >= 0) & ((out * way).sum(1) > 0)] = -2
        return face, hit.reshape(-1, 3), out

    def spots(self, face, point):
        """The place in the pictures of points on triangles."""
        return self.uv[face, 0] + np.einsum("nij,nj->ni", self.turn[face], point - self.corner[face, 0])


class Pictures:
    """Collects what the drops leave behind: dirt, damp and rust, for each square metre."""

    def __init__(self, count):
        self.sum = np.zeros((count, 3, SIZE * SIZE), np.float32)
        self.wait, self.many = [], 0

    def add(self, spot, dirt, damp, rust):
        good = spot[:, 0] >= 0
        self.wait.append([a[good].astype(np.float32) for a in (spot, dirt, damp, rust)])
        self.many += len(spot)
        if self.many > 8e6:
            self.flush()

    def flush(self):
        if not self.wait:
            return
        spot, *left = (np.concatenate(a) for a in zip(*self.wait))
        tile = spot[:, 0].astype(np.int32)
        x, y = ((spot[:, 0] - tile) * SIZE).astype(np.int64), (np.clip(spot[:, 1], 0, .99999) * SIZE).astype(np.int64)
        for t in range(len(self.sum)):
            here = tile == t
            at = y[here] * SIZE + x[here]
            for k, a in enumerate(left):
                self.sum[t, k] += np.bincount(at, a[here], SIZE * SIZE).astype(np.float32)
        self.wait, self.many = [], 0


def unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=1), 1e-9)[:, None]


class Rain:
    """Lets drops fall and follows them. lean(points): the way water leaves a level surface, shorter than 1 where it is
    slow, and which points are on open ground, where water runs far."""
    SMOOTH = {"glass": .15, "green": .3, "iron": .3, "tile": .2, "paving": .22}     # how much these soak up, next to stone

    def __init__(self, surface, pictures, lean, seed=1):
        self.s, self.out, self.lean, self.dice = surface, pictures, lean, np.random.default_rng(seed)
        self.soak = np.array([self.SMOOTH.get(k, 1.0) for k in surface.kinds])
        self.iron = surface.kinds.index("iron") if "iron" in surface.kinds else -1
        turn, n = np.random.default_rng(9), 16                # unevenness of the surface: it makes drops join in the same runs
        wide, tall = np.geomspace(.07, .9, n), turn.uniform(1.0, 5, n)
        way = turn.uniform(0, math.tau, n)
        self.waves = np.stack([np.cos(way) / wide, np.sin(way) / wide, turn.choice((-1, 1), n) / tall], 1) * math.tau
        self.phase, self.high = turn.uniform(0, math.tau, n), (wide / wide.max()) ** .25
        way = unit(turn.normal(0, 1, (12, 3)))                # and no surface is the same all over: some places hold more than others
        self.patches, self.shift = way / np.geomspace(.9, 7, 12)[:, None] * math.tau, turn.uniform(0, math.tau, 12)
        self.traces = []

    def fall(self, count, bounds, top, wind=(0, 0), spread=.15, keep=0, of=None, ground=None):
        """Rain over this area (x0, x1, y0, y1): one unit of water for each square metre, or count / of.
        ground: below this height one drop stands for three, as there is so much of it."""
        x0, x1, y0, y1 = bounds
        tilt = self.dice.normal(wind, spread, (count, 2))
        goal = np.stack([self.dice.uniform(x0, x1, count), self.dice.uniform(y0, y1, count)], 1)
        way = np.concatenate([tilt, -np.ones((count, 1))], 1)
        start = np.concatenate([goal - tilt * top, np.full((count, 1), top)], 1)
        face, p, out = self.s.cast(start, unit(way), 200)
        low = (p[:, 2] < ground) & (out[:, 2] > .7) if ground is not None else np.zeros(count, bool)
        hit = (face >= 0) & (~low | (self.dice.random(count) < 1 / 3))
        water = (x1 - x0) * (y1 - y0) / (of or count) * np.where(low[hit], 3, 1)
        self.run(face[hit], p[hit], out[hit], water, np.zeros(hit.sum()), water.copy(), keep, start[hit])

    def seep(self, count, face):
        """Water that starts on these triangles and is brown with rust."""
        area = self.s.area[face]
        face = face[self.dice.choice(len(face), count, p=area / area.sum())]
        a, b = self.dice.random((2, count))
        over = a + b > 1
        a[over], b[over] = 1 - a[over], 1 - b[over]
        c = self.s.corner[face]
        p = c[:, 0] + (c[:, 1] - c[:, 0]) * a[:, None] + (c[:, 2] - c[:, 0]) * b[:, None]
        water = np.full(count, area.sum() / count)
        self.run(face, p, self.s.normal[face], water, water * 1.0, water)

    def splash(self, face, p, normal, water, far):
        """Drops that land on something level throw dirt at what stands beside it."""
        level = (normal[:, 2] > .7) & (self.dice.random(len(face)) < .6)
        face, p, normal, water = face[level], p[level], normal[level], water[level]
        n = len(face)
        turn, up = self.dice.uniform(0, math.tau, n), self.dice.uniform(.2, 1.25, n)
        way = np.stack([np.cos(turn) * np.cos(up), np.sin(turn) * np.cos(up), np.sin(up)], 1)
        met, q, _ = self.s.cast(p + normal * .01, way, self.dice.exponential(far, n))
        ok = met >= 0
        met, q, water = met[ok], q[ok], water[ok]
        self.out.add(self.s.spots(met, q), water * .5, water * .35, np.zeros(len(met)))

    def cross(self, face, p, normal, way, step, met, q, out):
        """Level water fills joints and steps of a few centimetres, and goes on. Around what stands in its way, it runs along."""
        there = np.zeros(len(face), bool)
        some = np.flatnonzero((normal[:, 2] > .9) & ((met == -1) | ((met >= 0) & (out[:, 2] < .5))))
        high, reach = p[some] + (0, 0, .045), step[some] + self.dice.uniform(0, .05, len(some))
        wall, _, side = self.s.cast(high, way[some], reach)
        free = wall == -1
        go = some[free]
        f, r, o = self.s.cast(high[free] + way[go] * reach[free][:, None], np.tile((0., 0., -1.), (len(go), 1)), .085)
        good = (f >= 0) & (o[:, 2] > .7)
        go = go[good]
        met[go], q[go], out[go], there[go] = f[good], r[good], o[good], True
        stop = (wall >= 0) & (np.abs(side[:, 2]) < .5)
        go, side = some[stop], side[stop]
        along = way[go] - side * (way[go] * side).sum(1)[:, None] + side * .25 + self.dice.normal(0, .1, (len(go), 3))
        met[go], q[go], out[go], way[go] = face[go], p[go], normal[go], unit(along * (1, 1, 0)) * 2
        return there

    def run(self, face, p, normal, water, rust, whole, keep=0, start=None):
        s, dice = self.s, self.dice
        n = len(face)
        way, dirt = np.zeros((n, 3)), np.zeros(n)
        name = np.arange(n)
        trace = None
        if keep:
            picked = dice.choice(n, min(keep, n), replace=False)
            slot = np.full(n, -1)
            slot[picked] = np.arange(len(picked))
            above = p[picked] + unit(start[picked] - p[picked]) * .5
            trace = [[a, b] for a, b in zip(above, p[picked])]
        self.splash(face, p, normal, water, .12)
        for _ in range(1400):
            if not len(face):
                break
            up = normal[:, 2]
            pull = np.stack([normal[:, 0] * up, normal[:, 1] * up, up * up - 1], 1)     # gravity along the surface
            steep = np.linalg.norm(pull, axis=1)
            flat = steep < .16
            off = np.zeros_like(pull)
            some = np.flatnonzero(steep < .4)                 # a hollow fills up and spills over
            open_, slow = np.zeros(len(face), bool), np.zeros(len(face))
            to, open_[some] = self.lean(p[some])
            slow[some] = 1 - np.minimum(1, np.linalg.norm(to, axis=1))
            off[some, :2] = to * (np.where(up[some] > 0, .3, -.3) * np.minimum(1, (.4 - steep[some]) / .22))[:, None]
            off[open_] += dice.normal(0, .09, (open_.sum(), 3))
            pull += off - normal * (off * normal).sum(1)[:, None]
            uneven = (np.cos(p @ self.waves.T + self.phase) * self.high).sum(1) / 2.6 + dice.normal(0, .5, len(face))
            side = np.cross(normal, pull)
            way = way * .45 + pull + side * (uneven * np.where(open_, .35, np.where(flat, .9, .12)))[:, None]
            way = unit(way - normal * (way * normal).sum(1)[:, None])
            step = STEP * dice.uniform(.6, 1.4, len(face)) * np.where(open_, 1.6, 1)

            above = p + normal * LIFT
            met, q, out = s.cast(above, way, step + LIFT)          # something in the way
            far = above + way * step[:, None]
            no = np.flatnonzero(met == -1)
            met[no], q[no], out[no] = s.cast(far[no], -normal[no], LIFT + .02)                    # the same surface goes on
            crossed = self.cross(face, p, normal, way, step, met, q, out)
            inside = met == -2
            no = np.flatnonzero(met == -1)
            met[no], q[no], out[no] = s.cast(far[no] - normal[no] * (LIFT + .015), -way[no], step[no] + .04)     # round an edge
            under = np.zeros(len(face), bool)
            under[no] = (met[no] >= 0) & (out[no, 2] < -.15)
            drip = (met < 0) | (under & (dice.random(len(face)) < .2)) | ((out[:, 2] < -.3) & (dice.random(len(face)) < .025))
            no = np.flatnonzero(drip & ~inside)
            tilt = np.concatenate([dice.normal(0, .02, (len(no), 2)), -np.ones((len(no), 1))], 1)
            met[no], q[no], out[no] = s.cast(far[no] + normal[no] * .01, unit(tilt), 60)
            no = no[met[no] >= 0]
            self.splash(met[no], q[no], out[no], water[no] * 1.6, .22)

            if trace:
                for i in np.flatnonzero((slot[name] >= 0) & (met >= 0)):
                    trace[slot[name[i]]].append(q[i].copy())
            live = met >= 0
            face, p, normal, way, water, dirt, rust, whole, name, step, slow, crossed = (a[live] for a in (met, q, out, way, water, dirt, rust, whole, name, step, slow, crossed))

            up = normal[:, 2]                                 # take up dust and rust, and leave some of both
            level, soak = np.clip(up, 0, 1), self.soak[s.kind[face]]
            hold = np.exp(np.cos(p @ self.patches.T + self.shift).sum(1) * .36)
            dirt += water * step * (.10 + 2.2 * level ** 2)
            dirt = np.minimum(dirt, water * 1.6)
            lost = np.minimum(1, step * (.32 + .7 * level + .4 * (up < -.3)) * (1 + 2.5 * slow) * hold + .05 * crossed)
            left, brown = dirt * lost, rust * np.minimum(1, step * .55)
            drunk = water * np.minimum(1, step * (.16 + .8 * level) * soak * (1 + 2 * slow) * hold + .02 * crossed)
            self.out.add(s.spots(face, p), left * np.sqrt(soak), drunk, brown * np.where(s.kind[face] == self.iron, .3, 1))
            dirt, rust, water = dirt - left, rust - brown, water - drunk
            live = (water > whole * .06) & (dice.random(len(face)) > step * .06)
            face, p, normal, way, water, dirt, rust, whole, name = (a[live] for a in (face, p, normal, way, water, dirt, rust, whole, name))
        if trace:
            self.traces += [np.array(t, np.float32) for t in trace if len(t) > 12]


def cover(surface, tile):
    """Which pixels of a picture belong to a surface."""
    tri = surface.uv[(surface.uv[:, 0, 0] >= tile) & (surface.uv[:, 0, 0] < tile + 1)].astype(np.float64)
    tri[:, :, 0] -= tile
    tri *= SIZE
    low, high = np.floor(tri.min(1)).astype(int), np.ceil(tri.max(1)).astype(int) + 1
    out, size = np.zeros((SIZE, SIZE), bool), (high - low).max(1)
    edge = lambda a, b, x, y: (b[..., 0] - a[..., 0]) * (y - a[..., 1]) - (b[..., 1] - a[..., 1]) * (x - a[..., 0])
    for limit, before in zip((8, 16, 32, 64, 128, 256, 1e9), (0, 8, 16, 32, 64, 128, 256)):
        some = np.flatnonzero((size > before) & (size <= limit))
        for part in np.array_split(some, max(1, len(some) * min(limit, 64) ** 2 // 20_000_000 + 1)) if limit < 300 else some[:, None]:
            if not len(part):
                continue
            wide, tall = (high[part] - low[part]).max(0)
            y, x = np.mgrid[:tall, :wide]
            x, y = x[None] + low[part, 0][:, None, None], y[None] + low[part, 1][:, None, None]
            a, b, c = (tri[part, i][:, None, None] for i in range(3))
            e = [edge(p, q, x + .5, y + .5) for p, q in ((a, b), (b, c), (c, a))]
            inside = ((e[0] >= 0) & (e[1] >= 0) & (e[2] >= 0)) | ((e[0] <= 0) & (e[1] <= 0) & (e[2] <= 0))
            good = inside & (x < SIZE) & (y < SIZE)
            out[y[good], x[good]] = True
    return out


def blur(a, wide):
    reach = int(wide * 2.5 + .5)
    weight = np.exp(-.5 * (np.arange(-reach, reach + 1) / wide) ** 2)
    weight /= weight.sum()
    for axis in (0, 1):
        a = sum(w * np.roll(a, i, axis) for w, i in zip(weight, range(-reach, reach + 1)))
    return a


def settle(pictures, surface, soft):
    """What was left behind on each square metre, spread by soft[group] metres, and how many pixels there are to a metre."""
    pictures.flush()
    out = []
    for t, sums in enumerate(pictures.sum):
        mine = (surface.uv[:, 0, 0] >= t) & (surface.uv[:, 0, 0] < t + 1)
        d = surface.uv[mine, 1:] - surface.uv[mine, :1]
        dense = SIZE * math.sqrt(np.abs(d[:, 0, 0] * d[:, 1, 1] - d[:, 0, 1] * d[:, 1, 0]).sum() / 2 / surface.area[mine].sum())
        have = cover(surface, t)
        full = []
        for a, more in zip(sums, (1, 2, 1)):
            wide = max(.7, soft[t] * dense * more)
            near = np.maximum(blur(have.astype(np.float32), wide), 1e-3)
            full.append(blur(a.reshape(SIZE, SIZE) * dense ** 2 * have, wide) / near * have)
        out.append((np.stack(full, 2), have, dense))
    return out


def develop(full, have, strength):
    """From amounts to a picture from 0 to 1. strength: of dirt, damp and rust, and how much small amounts are lifted (below 1)."""
    full = 1 - np.exp(-(full * strength[:3]) ** strength[3])
    full[~have] = 0
    have = have.copy()
    for _ in range(4):                                        # no dark lines where two surfaces meet
        total, count = np.zeros_like(full), np.zeros(have.shape, np.float32)
        for axis, by in ((0, 1), (0, -1), (1, 1), (1, -1)):
            total += np.roll(full, by, axis)
            count += np.roll(have, by, axis)
        new = ~have & (count > 0)
        full[new] = total[new] / count[new][:, None]
        have |= new
    full[:3, :3] = 0
    return full


def save(pictures, folder):
    folder.mkdir(exist_ok=True)
    for i, a in enumerate(pictures):
        image = bpy.data.images.new(f"weather {i}", SIZE, SIZE, is_data=True)
        image.pixels.foreach_set(np.concatenate([a, np.ones((SIZE, SIZE, 1))], 2).astype(np.float32).ravel())
        image.file_format = "WEBP"
        image.save(filepath=str(folder / f"weather.{1001 + i}.webp"), quality=88)
        bpy.data.images.remove(image)


def simulate(groups, others, lean, bounds, top, folder, drops=1_500_000, winds=(((0, 0), 1),), rusty=(), strength=(), soft=(), ground=None, say=print):
    """The whole thing: rain from several winds, rust from iron, and pictures in the folder."""
    clock = time.time()
    surface, pictures = Surface(groups, others), Pictures(len(groups))
    rain = Rain(surface, pictures, lean)
    share = sum(w for _, w in winds)
    for wind, weight in winds:
        count = int(drops * weight / share)
        parts = max(1, round(count / 400_000))
        for part in range(parts):
            rain.fall(count // parts, bounds, top, wind, keep=500 if not part else 0, of=drops, ground=ground)
        say(f"wind {wind}: {time.time() - clock:.0f} s")
    iron = np.flatnonzero(surface.kind == rain.iron)
    for (x0, x1, y0, y1, z0, z1), count in rusty:
        c = surface.corner[iron].mean(1)
        here = iron[(c[:, 0] > x0) & (c[:, 0] < x1) & (c[:, 1] > y0) & (c[:, 1] < y1) & (c[:, 2] > z0) & (c[:, 2] < z1)]
        if len(here):
            rain.seep(count, here)
    done = []
    for (full, have, dense), power in zip(settle(pictures, surface, soft), strength):
        done.append(develop(full, have, power))
        some = [f"{name} " + "/".join(f"{x:.2g}" for x in np.percentile(full[..., k][have], (25, 50, 75, 95))) for k, name in enumerate(("dirt", "damp", "rust"))]
        say(f"{dense:.0f} pixels a metre, {have.mean():.0%} used, " + ", ".join(some))
    save(done, folder)
    traces = sorted(rain.traces, key=len, reverse=True)
    np.savez_compressed(folder / "traces.npz", shape=shape(groups), sizes=[len(t) for t in traces], millimetres=np.round(np.concatenate(traces) * 1000).astype(np.int16))
    say(f"{len(traces)} traces kept, {time.time() - clock:.0f} s")
    return rain


# --- putting it on the building -----------------------------------------------------------------
def overlay(folder, count):
    """A node group that lays the pictures over a material. "Amount" in it turns all of them up or down."""
    image = bpy.data.images.get(LAYER)
    if image:
        bpy.data.images.remove(image)
    image = bpy.data.images.load(str(folder / "weather.1001.webp"))
    image.name, image.source, image.filepath = LAYER, "TILED", str(folder / "weather.<UDIM>.webp")
    for i in range(1, count):
        image.tiles.new(1001 + i)
    image.colorspace_settings.name = "Non-Color"
    tree = bpy.data.node_groups.get("Weathering") or bpy.data.node_groups.new("Weathering", "ShaderNodeTree")
    tree.nodes.clear()
    tree.interface.clear()
    for name, kind in (("Color", "Color"), ("Roughness", "Float"), ("Dirt", "Color"), ("Moss", "Color"), ("Mossy", "Float")):
        tree.interface.new_socket(name, in_out="INPUT", socket_type="NodeSocket" + kind)
    for name, kind in (("Color", "Color"), ("Roughness", "Float")):
        tree.interface.new_socket(name, in_out="OUTPUT", socket_type="NodeSocket" + kind)
    new, link = lambda kind: tree.nodes.new("ShaderNode" + kind), tree.links.new

    def put(value, socket):
        link(value, socket) if hasattr(value, "links") else setattr(socket, "default_value", value)

    def sum_(how, *values):
        n = new("Math")
        n.operation, n.use_clamp = how, how != "ADD"
        for v, i in zip(values, n.inputs):
            put(v, i)
        return n.outputs[0]

    def mix(how, much, a, b):
        n = new("MixRGB")
        n.blend_type = how
        for v, i in zip((much, a, b), n.inputs):
            put(v, i)
        return n.outputs[0]
    given, out = tree.nodes.new("NodeGroupInput").outputs, tree.nodes.new("NodeGroupOutput").inputs
    amount, place, picture, split, where, noise = (new(k) for k in ("Value", "UVMap", "TexImage", "SeparateColor", "TexCoord", "TexNoise"))
    amount.name = amount.label = "Amount"
    amount.outputs[0].default_value = 1
    place.uv_map, picture.image, picture.extension = LAYER, image, "CLIP"
    link(place.outputs[0], picture.inputs[0])
    link(picture.outputs[0], split.inputs[0])
    link(where.outputs["Object"], noise.inputs["Vector"])
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 7, 5
    rough = sum_("MULTIPLY_ADD", noise.outputs[0], 1.5, .25)      # uneven, as stone takes it up
    rough.node.use_clamp = False
    dirt, damp, rust = (sum_("MULTIPLY", sum_("MULTIPLY", split.outputs[i], amount.outputs[0]), rough) for i in range(3))
    moss = new("MapRange")
    moss.interpolation_type = "SMOOTHSTEP"
    for k, v in (("Value", damp), ("From Min", .30), ("From Max", .95)):
        put(v, moss.inputs[k])
    moss = sum_("MULTIPLY", moss.outputs[0], given["Mossy"])
    colour = mix("MULTIPLY", dirt, given["Color"], given["Dirt"])
    colour = mix("MULTIPLY", rust, colour, (.62, .24, .07, 1))
    colour = mix("MIX", moss, colour, given["Moss"])
    link(colour, out["Color"])
    dull = sum_("MAXIMUM", sum_("MULTIPLY", dirt, .6), moss)
    blend = new("Mix")
    for v, i in zip((dull, given["Roughness"], .92), (0, 2, 3)):  # input 1 is for vectors
        put(v, blend.inputs[i])
    link(blend.outputs[0], out["Roughness"])
    return tree


def trails(folder, collection, material, thick=.008):
    """The traces of some of the drops, as threads."""
    kept = np.load(folder / "traces.npz")
    threads = bpy.data.hair_curves.new("Water trails")
    threads.add_curves(kept["sizes"].tolist())
    threads.set_types(type="POLY")
    threads.position_data.foreach_set("vector", (kept["millimetres"] / 1000).astype(np.float32).ravel())
    threads.attributes.new("radius", "FLOAT", "POINT").data.foreach_set("value", np.full(len(kept["millimetres"]), thick, np.float32))
    threads.materials.append(material)
    o = bpy.data.objects.new("Water trails", threads)
    collection.objects.link(o)
    return o


def fits(folder, groups):
    """Whether there are pictures, and they were made for the building as it is now."""
    file = folder / "traces.npz"
    if not file.exists():
        return False
    was, now = np.load(file)["shape"], np.array(shape(groups))
    return len(was) == len(now) and bool(np.all(np.abs(was - now) < .25))

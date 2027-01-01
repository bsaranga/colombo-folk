"""Runs inside Blender, started by make.py: turns heavy plants into light ones and takes the pictures for them.

Near version: a simplified trunk, and flat cards that each show a real clump of leaves.
Far version: one card that always faces the viewer and shows the whole plant, from the nearest of 40 directions.
All clumps lie next to each other in front of one camera, so a whole sheet of pictures is a single render.
"""
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[sys.argv.index("--") + 1])

SHEET = 2048                                              # pixels
FRAME, AROUND, UP = 128, 8, (5, 22, 40, 60, 85)           # far pictures: size, directions around, degrees above the horizon
UNIT = .01                                                # one pixel on the sheet, in Blender's metres
PLANTS = json.loads((HERE / "plants.json").read_text())


# --- shapes as plain numbers ---------------------------------------------------------------------
class Shape:
    """Loose triangles: corners (n, 3, 3), pictures (n, 3, 2), colours (n, 3, 3), a material and "is it wood" for each."""

    def __init__(self, at, uv, colour, skin, wood):
        self.at, self.uv, self.colour, self.skin, self.wood = at, uv, colour, skin, wood

    def pick(self, which):
        return Shape(*(getattr(self, k)[which] for k in ("at", "uv", "colour", "skin", "wood")))

    @staticmethod
    def join(shapes):
        return Shape(*(np.concatenate([getattr(s, k) for s in shapes]) for k in ("at", "uv", "colour", "skin", "wood")))


class Light:
    """The near versions: pieces of (corners, normals, places in the picture, colours, triangles) by plant."""

    def __init__(self):
        self.pieces = {}

    def add(self, name, at, normal, uv, colour, index):
        self.pieces.setdefault(name, []).append((np.asarray(at, float), np.asarray(normal, float), np.asarray(uv, float), np.broadcast_to(np.asarray(colour, float), (len(at), 3)), np.asarray(index, int).reshape(-1, 3)))

    def save(self, path):
        flat = {}
        for name, pieces in self.pieces.items():
            starts = np.cumsum([0] + [len(p[0]) for p in pieces[:-1]])
            for i, kind in enumerate(("at", "normal", "uv", "colour")):
                flat[f"{name}:{kind}"] = np.concatenate([p[i] for p in pieces])
            flat[f"{name}:index"] = np.concatenate([p[4] + s for p, s in zip(pieces, starts)])
        np.savez(path, **flat)


SKINS = []                                                # every material: (name, colour picture, see-through picture)


def read(name, wood):
    """An object of a downloaded file."""
    mesh = bpy.data.objects[name].data
    mesh.calc_loop_triangles()
    count = len(mesh.loop_triangles)
    get = lambda things, what, size, kind: (lambda a: (things.foreach_get(what, a), a)[1])(np.empty(size, kind))
    points = get(mesh.vertices, "co", len(mesh.vertices) * 3, np.float32).reshape(-1, 3)
    corners = get(mesh.loop_triangles, "vertices", count * 3, np.int32).reshape(-1, 3)
    loops = get(mesh.loop_triangles, "loops", count * 3, np.int32).reshape(-1, 3)
    uv = get(mesh.uv_layers.active.uv, "vector", len(mesh.loops) * 2, np.float32).reshape(-1, 2)
    slots = []
    for m in mesh.materials:
        files = [Path(bpy.path.abspath(n.image.filepath)).resolve() for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
        folder = files[0].parent
        base = next(f for f in files if "_diff_" in f.name and "dry" not in f.name)
        stem = base.name.split("_diff_")[0]
        clear = next((f for f in folder.glob(f"{stem}_alpha_*")), None) or next((f for f in files if "_alpha_" in f.name), None)
        key = (m.name, str(base), clear and str(clear))
        if key not in SKINS:
            SKINS.append(key)
        slots.append((SKINS.index(key), bool(wood) and (m.name.split(".")[0] == wood or m.name.split(".")[0].endswith("_" + wood))))
    which = get(mesh.loop_triangles, "material_index", count, np.int32)
    return Shape(points[corners], uv[loops], np.ones((count, 3, 3), np.float32), np.array([s for s, _ in slots])[which], np.array([w for _, w in slots])[which])


def turned(at, degrees):
    a = math.radians(degrees)
    return at @ np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]], np.float32)


def painted(triangles, colours, wood=False):
    """A shape without pictures, only colours."""
    key = ("painted", None, None)
    if key not in SKINS:
        SKINS.append(key)
    at = np.asarray(triangles, np.float32)
    colour = np.broadcast_to(np.asarray(colours, np.float32).reshape(len(at) if np.ndim(colours) > 1 else 1, 1, 3), (len(at), 3, 3)).copy()
    return Shape(at, np.zeros((len(at), 3, 2), np.float32), colour, np.full(len(at), SKINS.index(key)), np.full(len(at), wood))


def tube(path, radii, colour, sides=10):
    """A stem along these points."""
    path, rings = np.asarray(path, float), []
    for i, (p, r) in enumerate(zip(path, radii)):
        d = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        d /= np.linalg.norm(d)
        x = np.cross(d, (0, 1, 0))
        x /= np.linalg.norm(x)
        y = np.cross(d, x)
        rings.append([p + r * (math.cos(a) * x + math.sin(a) * y) for a in np.arange(sides) * 2 * math.pi / sides])
    out, tint = [], []
    for k, (low, high) in enumerate(zip(rings, rings[1:])):
        for i in range(sides):
            j = (i + 1) % sides
            out += [(low[i], low[j], high[j]), (low[i], high[j], high[i])]
            tint += [np.array(colour) * (.82 + .3 * ((k * 7) % 5) / 5)] * 2
    return out, tint


BARK = HERE / "source" / "island_tree_02" / "textures" / "island_tree_02_branches_diff_1k.png"
EVEN = np.array([3.1, 3.7, 4.7])                          # makes it grey and half as bright as white, so that each plant can give it its own colour


def folded(x):
    """Back and forth between 0 and 1, so that a picture repeats without a seam."""
    return 1 - np.abs(np.mod(x, 2) - 1)


# --- palms and bananas, from nothing --------------------------------------------------------------
def bent(length, droop, lift, steps):
    """A leaf's midrib seen from the side: it leaves the crown at `lift` degrees and hangs down by `droop` degrees at its end."""
    angle = np.radians(lift - droop * np.linspace(0, 1, steps) ** 1.4)
    step = length / (steps - 1)
    out, up = np.concatenate([[0], np.cumsum(np.cos(angle[:-1]) * step)]), np.concatenate([[0], np.cumsum(np.sin(angle[:-1]) * step)])
    return np.column_stack([out, up])


def frond(dice, green):
    """One palm leaf lying flat: its stalk runs along x from 0 to 1, leaflets to both sides of it. Triangles and colours."""
    out, tint = [], []
    for side in (-1, 1):
        for t in np.linspace(.14, .995, 74):
            long = .19 * math.sin(math.pi * min(1, .22 + t * .86)) ** .7 * dice.uniform(.85, 1.1) + .015
            lean, wide = math.radians(58 - 30 * t + dice.uniform(-6, 6)), .0085
            tip = (t + math.cos(lean) * long, side * math.sin(lean) * long)
            shade = np.array(green) * dice.uniform(.72, 1.15) * (1 + .25 * t)
            out.append([(t - wide, 0, 0), (t + wide, 0, 0), (*tip, -.02 * dice.random())])
            out.append([(t + wide * .2, side * .02, .002), ((t + tip[0]) / 2 + wide * 1.5, (tip[1]) / 2, .002), (*tip, 0)])
            tint += [shade, shade * 1.12]
    stalk = np.array([.42, .44, .18])
    out += [[(0, -.007, .004), (1, 0, .004), (0, .007, .004)]]
    return out, tint + [stalk]


def blade(dice, green):
    """One banana leaf lying flat, torn by the wind."""
    out, tint = [], []
    cuts = np.unique(np.concatenate([np.linspace(0, 1, 40), dice.random(14)]))
    half = lambda t: .135 * math.sin(math.pi * min(1, .06 + .97 * t)) ** .45
    for side in (-1, 1):
        gap = 0
        for a, b in zip(cuts, cuts[1:]):
            torn = dice.random() < .2
            gap = .006 if torn else 0
            lean = .05
            p = [(a + gap, 0, 0), (b, 0, 0), (min(1, b + lean * half(b) * 4), side * half(b) * (.8 if torn else 1), 0), (min(1, a + gap + lean * half(a) * 4), side * half(a), 0)]
            shade = np.array(green) * dice.uniform(.9, 1.08) * (.86 if side < 0 else 1)
            out += [[p[0], p[1], p[2]], [p[0], p[2], p[3]]]
            tint += [shade, shade]
    out.append([(0, -.009, .004), (1, 0, .004), (0, .009, .004)])
    return out, tint + [np.array([.50, .56, .22])]


def leaf_strip(flat, wide, length, droop, lift, turn, foot, fold, segments):
    """Lays a flat leaf (x from 0 to 1) along its bent midrib, its sides folded down. Returns the function that moves points, and a light strip."""
    line = bent(length, droop, lift, 24)
    a = math.radians(turn)
    out, across = np.array([math.cos(a), math.sin(a), 0]), np.array([-math.sin(a), math.cos(a), 0])

    def put(p):
        p = np.asarray(p, float)
        t = np.clip(p[..., 0], 0, 1.12) * 23
        i = np.minimum(t.astype(int), 22)
        at = line[i] + (line[i + 1] - line[i]) * (t - i)[..., None]
        d = line[i + 1] - line[i]
        d = d / np.linalg.norm(d, axis=-1, keepdims=True)
        side, down = p[..., 1] * length, np.abs(p[..., 1]) * length * math.tan(math.radians(fold))
        level = at[..., 0] + d[..., 1] * down
        high = at[..., 1] - d[..., 0] * down
        return foot + out * level[..., None] + across * side[..., None] + np.array([0, 0, 1]) * high[..., None]
    cards = []
    stops = np.linspace(0, 1.03, segments + 1)
    for low, high in zip(stops, stops[1:]):
        for s in (-1, 1):
            corners = np.array([(low, 0), (high, 0), (high, s * wide), (low, s * wide)])
            cards.append((put(np.column_stack([corners, np.zeros(4)])), corners))
    return put, cards


def palm(dice):
    """(heavy shape, light wood, cards of the near version as [(tile, four corners, where on the tile)], flat tiles)"""
    high, lean = 13.5, 2.2
    path = [(lean * (t ** 1.8), .25 * math.sin(t * 3), high * t) for t in np.linspace(0, 1, 34)]
    radii = [.2 + .2 * max(0, 1 - t * 9) - .07 * t for t in np.linspace(0, 1, 34)]
    bark = (.23, .195, .155)
    heavy = [painted(*tube(path, radii, bark, 14), wood=True)]
    light = painted(*tube(path[::6] + path[-1:], radii[::6] + radii[-1:], bark, 5), wood=True)
    crown = np.array(path[-1])
    greens = [(.072, .135, .024), (.19, .155, .045)]
    tiles, cards = [painted(*frond(dice, g)) for g in greens], []
    count = 25
    for i in range(count):
        t = i / (count - 1)                                 # from the young ones in the middle to the old ones that hang
        old = t > .9
        put, strips = leaf_strip(None, .205, 4.7 * (1 - .3 * (1 - t) ** 2) * dice.uniform(.93, 1.07), 58 + 42 * t, 78 - 92 * t, i * 137.5, crown + (0, 0, .15), 22, 4)
        flat = tiles[int(old)]
        heavy.append(Shape(put(flat.at).astype(np.float32), flat.uv, flat.colour, flat.skin, flat.wood))
        cards += [(int(old), at, corners) for at, corners in strips]
    nuts, tint = [], []
    for i in range(11):
        a, r = i * 2.4, .33 + .06 * (i % 3)
        c = crown + np.array([math.cos(a) * r, math.sin(a) * r, -.25 - .16 * (i % 3)])
        x = np.array([(1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0)]) * .15
        for p, q in zip(x, np.roll(x, -1, 0)):
            for z in (.18, -.18):
                nuts.append((c + p, c + q, c + (0, 0, z)))
                tint.append((.30, .25, .07) if i % 2 else (.18, .22, .05))
    heavy.append(painted(nuts, tint, wood=True))
    return Shape.join(heavy), Shape.join([light, painted(nuts[::1], tint, wood=True)]), cards, tiles


def banana(dice):
    heavy, light, cards = [], [], []
    tiles = [painted(*blade(dice, g)) for g in ((.115, .215, .034), (.165, .235, .05))]
    for k, (x, y, size) in enumerate(((0, 0, 1), (.95, .35, .82), (-.35, .95, .66))):
        high, foot = 2.5 * size, np.array([x, y, 0])
        path = [foot + (.1 * t * (k - 1), .05 * t, high * t) for t in np.linspace(0, 1, 8)]
        radii = [.15 * size * (1 - .45 * t) for t in np.linspace(0, 1, 8)]
        heavy.append(painted(*tube(path, radii, (.27, .27, .12), 12), wood=True))
        light.append(painted(*tube(path[::7], radii[::7], (.27, .27, .12), 5), wood=True))
        for i in range(8):
            t = i / 7
            put, strips = leaf_strip(None, .15, 2.5 * size * dice.uniform(.85, 1.1), 60 + 50 * t, 80 - 55 * t, i * 137.5 + k * 50, path[-1], 18, 4)
            flat = tiles[i % 2]
            heavy.append(Shape(put(flat.at).astype(np.float32), flat.uv, flat.colour, flat.skin, flat.wood))
            cards += [(i % 2, at, corners) for at, corners in strips]
    return Shape.join(heavy), Shape.join(light), cards, tiles


# --- from heavy to light ---------------------------------------------------------------------------
def clumps_of(points, count, dice):
    """Groups of points that lie together (k-means): the number of its group for each."""
    some = points[dice.choice(len(points), min(len(points), 12000), replace=False)]
    middles = some[dice.choice(len(some), count, replace=False)]
    nearest = lambda p: np.concatenate([((c[:, None] - middles[None]) ** 2).sum(-1).argmin(1) for c in np.array_split(p, max(1, len(p) // 20000))])
    for _ in range(25):
        group = nearest(some)
        middles = np.array([some[group == i].mean(0) if (group == i).any() else some[dice.integers(len(some))] for i in range(count)])
    return nearest(points)


def simplified(shape, triangles):
    """Fewer triangles, by Blender's own tool. Returns corners, normals."""
    points, index = np.unique(shape.at.reshape(-1, 3).round(4), axis=0, return_inverse=True)
    mesh = bpy.data.meshes.new("wood")
    mesh.from_pydata(points.tolist(), [], index.reshape(-1, 3).tolist())
    mesh.validate()
    thing = bpy.data.objects.new("wood", mesh)
    bpy.context.scene.collection.objects.link(thing)
    thing.modifiers.new("fewer", "DECIMATE").ratio = min(1, triangles / len(index.reshape(-1, 3)))
    light = thing.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    light.calc_loop_triangles()
    at = np.array([v.co[:] for v in light.vertices])
    normal = np.array([v.normal[:] for v in light.vertices])
    index = np.array([t.vertices[:] for t in light.loop_triangles])
    bpy.data.objects.remove(thing)
    return at, normal, index


class Sheet:
    """Places for pictures, in rows. The bark has the corner at the end of the first ones."""
    bark = 256, 512

    def __init__(self):
        self.x = self.y = self.row = 0

    def place(self, wide, high):
        if self.x + wide + 4 > SHEET - (self.bark[0] + 4) * (self.y < self.bark[1] + 4):
            self.x, self.y, self.row = 0, self.y + self.row, 0
        at = self.x + 2, self.y + 2
        self.x, self.row = self.x + wide + 4, max(self.row, high + 4)
        if self.y + self.row > SHEET:
            sys.exit("The sheet for the near versions is full: lower some `pixels` in plants.json")
        return at


def outward(points, middle, size):
    """The direction away from the middle of the crown: leaves lit as one round thing look better than each by itself."""
    d = (points - middle) / size
    d = d + (0, 0, .25)
    return d / np.maximum(np.linalg.norm(d, axis=-1, keepdims=True), 1e-6)


def depth_shade(points, middle, size):
    """Darker inside the crown and at its underside."""
    d = (points - middle) / size
    r = np.linalg.norm(d, axis=-1)
    return np.clip(.42 + .62 * np.clip(r, 0, 1) ** 1.5 + .10 * d[..., 2], .35, 1.08)


def put_mesh(name, at, uv, colour, skins, crown, collection):
    """Loose triangles as an object of Blender, with the direction away from the crown as an extra."""
    n = len(at)
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(n * 3)
    mesh.vertices.foreach_set("co", at.astype(np.float32).ravel())
    mesh.loops.add(n * 3)
    mesh.loops.foreach_set("vertex_index", np.arange(n * 3, dtype=np.int32))
    mesh.polygons.add(n)
    mesh.polygons.foreach_set("loop_start", np.arange(n, dtype=np.int32) * 3)
    mesh.uv_layers.new(name="uv").uv.foreach_set("vector", uv.astype(np.float32).ravel())
    mesh.attributes.new("paint", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", colour.astype(np.float32).ravel())
    mesh.attributes.new("crown", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", crown.astype(np.float32).ravel())
    used = np.unique(skins)
    for s in used:
        mesh.materials.append(MATERIALS[s])
    mesh.polygons.foreach_set("material_index", np.searchsorted(used, skins).astype(np.int32))
    mesh.update()
    thing = bpy.data.objects.new(name, mesh)
    collection.objects.link(thing)
    return thing


MATERIALS, SWITCH = {}, []


def make_materials():
    for i, (name, base, clear) in enumerate(SKINS):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nodes, link = m.node_tree.nodes, m.node_tree.links.new
        nodes.clear()
        out, mix, glow, through = (nodes.new(t) for t in ("ShaderNodeOutputMaterial", "ShaderNodeMixShader", "ShaderNodeEmission", "ShaderNodeBsdfTransparent"))
        link(through.outputs[0], mix.inputs[1]), link(glow.outputs[0], mix.inputs[2]), link(mix.outputs[0], out.inputs[0])
        mix.inputs[0].default_value = 1
        paint, crown = nodes.new("ShaderNodeAttribute"), nodes.new("ShaderNodeAttribute")
        paint.attribute_name, crown.attribute_name = "paint", "crown"
        colour = paint.outputs["Vector"]
        if base:
            picture = nodes.new("ShaderNodeTexImage")
            picture.image = bpy.data.images.load(base, check_existing=True)
            times = nodes.new("ShaderNodeVectorMath")
            times.operation = "MULTIPLY"
            link(picture.outputs[0], times.inputs[0]), link(colour, times.inputs[1])
            colour = times.outputs[0]
        if clear:
            picture = nodes.new("ShaderNodeTexImage")
            picture.image = bpy.data.images.load(clear, check_existing=True)
            picture.image.colorspace_settings.name = "Non-Color"
            sharp = nodes.new("ShaderNodeMath")
            sharp.operation, sharp.inputs[1].default_value = "GREATER_THAN", .4
            link(picture.outputs[0], sharp.inputs[0]), link(sharp.outputs[0], mix.inputs[0])
        # The normal: half the leaf's own, half the crown's, as a colour.
        own, world, both, one, half = nodes.new("ShaderNodeNewGeometry"), nodes.new("ShaderNodeVectorTransform"), nodes.new("ShaderNodeVectorMath"), nodes.new("ShaderNodeVectorMath"), nodes.new("ShaderNodeVectorMath")
        world.vector_type, world.convert_from, world.convert_to = "NORMAL", "OBJECT", "WORLD"
        link(crown.outputs["Vector"], world.inputs[0])
        both.operation = "MULTIPLY_ADD"
        both.inputs[1].default_value = (.55,) * 3
        link(own.outputs["Normal"], both.inputs[0]), link(world.outputs[0], both.inputs[2])
        one.operation = "NORMALIZE"
        link(both.outputs[0], one.inputs[0])
        half.operation = "MULTIPLY_ADD"
        half.inputs[1].default_value = half.inputs[2].default_value = (.5,) * 3
        link(one.outputs[0], half.inputs[0])
        SWITCH.append((m.node_tree, glow.inputs[0], {"base": colour, "normal": half.outputs[0]}))
        MATERIALS[i] = m


def shoot(path, collection, kind, samples=24):
    """One picture of everything in the collection, seen from above."""
    scene = bpy.context.scene
    for other in bpy.context.view_layer.layer_collection.children:
        other.exclude = other.collection is not collection
    for tree, socket, kinds in SWITCH:
        tree.links.new(kinds[kind], socket)
    scene.view_settings.view_transform = "Standard" if kind == "base" else "Raw"
    scene.cycles.samples = samples
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def main():
    dice = np.random.default_rng(4)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    shapes = {}
    for name, how in PLANTS.items():
        if "built" in how:
            shapes[name] = {"palm": palm, "banana": banana}[how["built"]](dice)
            continue
        file = HERE / "source" / how["from"] / f"{how['from']}.blend"
        wanted = [o[0] for o in how["objects"]]
        with bpy.data.libraries.load(str(file)) as (_, into):
            into.objects = list(dict.fromkeys(wanted))
        parts = []
        for object_name, x, y, turn in (o + [0, 0, 0][len(o) - 1:] for o in how["objects"]):
            shape = read(object_name, how.get("wood"))
            shape.at = (turned(shape.at, turn) + np.float32([x, y, 0])) * how["scale"]
            parts.append(shape)
        shape = Shape.join(parts)
        shape.at[..., 2] -= np.percentile(shape.at[..., 2], .05)
        shape.colour *= np.where(shape.wood[:, None, None], 1, np.float32(how.get("tint", (1, 1, 1))))
        shapes[name] = shape
        print(f"READ {name}: {len(shape.at):,} triangles, {np.ptp(shape.at.reshape(-1, 3), 0).round(1)} m", flush=True)
    SKINS.append(("bark", str(BARK), None))
    make_materials()

    near, far = (bpy.data.collections.new(n) for n in ("near", "far"))
    for c in (near, far):
        bpy.context.scene.collection.children.link(c)
    sheet, light, about = Sheet(), Light(), {}
    uv_of = lambda x, y: np.column_stack([np.asarray(x) / SHEET, np.asarray(y) / SHEET])
    square = np.array([[(0, 0, 0), (1, 0, 0), (1, 1, 0)], [(0, 0, 0), (1, 1, 0), (0, 1, 0)]], float)
    strip = SHEET - sheet.bark[0] - 2, 2
    bark_at = lambda u, v: uv_of(strip[0] + 3 + np.asarray(u) * 250, strip[1] + 3 + np.asarray(v) * 506)
    put_mesh("bark", (square * (256, 512, 1) + (*strip, 0)) * UNIT, square[..., :2], np.ones((2, 3, 3)) * EVEN, np.full(2, len(SKINS) - 1), np.tile((0., 0, 1), (2, 3, 1)), near)
    far_place = 0
    for name, how in PLANTS.items():
        made = shapes[name]
        built = isinstance(made, tuple)
        heavy = made[0] if built else made
        leaves = heavy.pick(~heavy.wood)
        points = leaves.at.reshape(-1, 3)
        low, high = np.percentile(points, (1, 99), axis=0)
        middle, size = (low + high) / 2, (high - low) / 2
        if not how.get("wood") and not built:
            middle[2], size[2] = 0, high[2]
        px = how["pixels"]
        count = 0

        def tile(shape, origin, axes, x0, y0, x1, y1, crown, shade):
            """Lays a part of the plant on the sheet, flat: seen along the third axis. Returns where a point of its plane ends up."""
            wide, tall = math.ceil((x1 - x0) * px), math.ceil((y1 - y0) * px)
            at = sheet.place(wide, tall)
            flat = (shape.at - origin) @ np.array(axes).T
            inside = (flat[..., 0].min(1) > x0) & (flat[..., 0].max(1) < x1) & (flat[..., 1].min(1) > y0) & (flat[..., 1].max(1) < y1)
            flat = flat[inside]
            flat = np.stack([flat[..., 0] - x0, flat[..., 1] - y0, flat[..., 2]], -1) * px * UNIT + (at[0] * UNIT, at[1] * UNIT, 0)
            put_mesh(f"{name}-{at}", flat, shape.uv[inside], shape.colour[inside] * shade[inside][..., None], shape.skin[inside], crown[inside] @ np.array(axes).T, near)
            return lambda x, y: uv_of(at[0] + (np.asarray(x) - x0) * px, at[1] + (np.asarray(y) - y0) * px)

        def card(corners, uv):
            light.add(name, corners, outward(corners, middle, size), uv, np.ones(3), [(0, 1, 2), (0, 2, 3)])

        shade = depth_shade(leaves.at, middle, size)
        if built:
            _, wood, cards, tiles = made
            flat_up = np.tile((0., 0, 1), (1, 3, 1))
            wide = max(abs(corners[:, 1]).max() for _, _, corners in cards)
            real = 4.7 if name == "palm" else 2.5
            places = []
            for t in tiles:
                grown = Shape(t.at * real, t.uv, t.colour, t.skin, t.wood)
                places.append(tile(grown, np.zeros(3), np.eye(3), -.01 * real, -wide * real, 1.035 * real, wide * real, np.broadcast_to(flat_up, t.at.shape), np.ones(t.at.shape[:2])))
            for which, corners, on in cards:
                tone = depth_shade(corners, middle, size)[:, None] * .5 + .55
                light.add(name, corners, outward(corners, middle, size), places[which](on[:, 0] * real, on[:, 1] * real), np.minimum(1, np.repeat(tone, 3, 1)), [(0, 1, 2), (0, 2, 3)])
            corner = wood.at.reshape(-1, 3)
            flat = np.cross(wood.at[:, 1] - wood.at[:, 0], wood.at[:, 2] - wood.at[:, 0])
            light.add(name, corner, np.repeat(flat / np.maximum(np.linalg.norm(flat, axis=1, keepdims=True), 1e-9), 3, 0), bark_at(folded(np.tile([0, .5, 1], len(corner) // 3)), folded(corner[:, 2] / 2.2)), np.clip(wood.colour.reshape(-1, 3) * 2, 0, 1), np.arange(len(corner)).reshape(-1, 3))
            heavy.colour[~heavy.wood] *= (depth_shade(leaves.at, middle, size)[..., None] * .5 + .55).astype(np.float32)
        else:
            crown = outward(leaves.at, middle, size)
            centres = leaves.at.mean(1)
            if "clumps" in how:
                group = clumps_of(centres, how["clumps"], dice)
                for g in range(how["clumps"]):
                    one = leaves.pick(group == g)
                    if len(one.at) < 20:
                        continue
                    p = one.at.reshape(-1, 3)
                    origin = p.mean(0)
                    _, _, axes = np.linalg.svd((p - origin)[:: max(1, len(p) // 4000)], full_matrices=False)
                    for u, v in ((0, 1), (0, 2)):
                        x, y = axes[u], axes[v]
                        z = np.cross(x, y)
                        if z @ (origin - middle) < 0:                 # its good side to the outside
                            y, z = -y, -z
                        flat = (p - origin) @ np.array([x, y]).T
                        (x0, y0), (x1, y1) = np.percentile(flat, (.12, 99.88), axis=0)
                        where = tile(one, origin, (x, y, z), x0, y0, x1, y1, crown[group == g], shade[group == g])
                        ends = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
                        card(origin + ends[:, :1] * x + ends[:, 1:] * y, where(ends[:, 0], ends[:, 1]))
            else:                                                     # small things: three standing cards and a lying one
                p = leaves.at.reshape(-1, 3)
                origin = np.array([*np.median(p, 0)[:2], 0])
                for a in (0, 60, 120, None):
                    x = np.array([1., 0, 0]) if a is None else np.array([math.cos(math.radians(a)), math.sin(math.radians(a)), 0])
                    y = np.array([0., 1, 0]) if a is None else np.array([0., 0, 1])
                    flat = (p - origin) @ np.array([x, y]).T
                    (x0, y0), (x1, y1) = np.percentile(flat, (.4, 99.6), axis=0)
                    where = tile(leaves, origin, (x, y, np.cross(x, y)), x0, y0, x1, y1, crown, shade)
                    ends = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
                    lift = np.array([0, 0, high[2] * .45]) if a is None else 0
                    card(origin + lift + ends[:, :1] * x + ends[:, 1:] * y, where(ends[:, 0], ends[:, 1]))
            leaves.colour = leaves.colour * shade[..., None].astype(np.float32)
            wood = heavy.pick(heavy.wood)
            if len(wood.at):
                at, normal, index = simplified(wood, how["trunk"])
                bark = np.array(how.get("bark", (.115, .092, .072)))
                light.add(name, at, normal, bark_at(folded((at[:, 0] - at[:, 1]) * .8), folded((at[:, 2] + .3 * at[:, 0]) / 2.5)), 2 * bark * (.75 + .5 * dice.random((len(at), 1))), index)
            heavy = Shape.join([leaves, wood])

        top = float(np.percentile(heavy.at[..., 2], 99.9))
        about[name] = {"about": how["about"], "height": round(top, 2), "wide": round(float(max(high[:2] - low[:2])), 2), "triangles": sum(len(p[4]) for p in light.pieces[name]), "was": int(len(heavy.at))}
        if how.get("far"):
            # Forty pictures of the whole plant, all around it and from low to high.
            p = heavy.at.reshape(-1, 3)[:: max(1, len(heavy.at) // 30000)]
            centre = np.array([*np.median(points, 0)[:2] * (name != "palm"), top / 2])
            reach = float(np.percentile(np.linalg.norm(p - centre, axis=1), 99.9)) * 1.02
            column, row = far_place % 2 * FRAME * AROUND, far_place // 2 * FRAME * len(UP)
            about[name]["far"] = {"x": column / SHEET, "y": row / SHEET, "reach": round(reach, 3), "middle": [round(float(v), 3) for v in centre]}
            first = put_mesh(name, heavy.at - centre, heavy.uv, heavy.colour, heavy.skin, outward(heavy.at, middle, size), far)
            for i in range(AROUND * len(UP)):
                thing = first if i == 0 else bpy.data.objects.new(f"{name}-{i}", first.data)
                if i:
                    far.objects.link(thing)
                k, e = i % AROUND, UP[i // AROUND]
                turn, tilt = math.radians(-90 - k * 360 / AROUND), math.radians(e - 90)
                z = np.array([[math.cos(turn), -math.sin(turn), 0], [math.sin(turn), math.cos(turn), 0], [0, 0, 1]])
                x = np.array([[1, 0, 0], [0, math.cos(tilt), -math.sin(tilt)], [0, math.sin(tilt), math.cos(tilt)]])
                whole = np.eye(4)
                whole[:3, :3] = x @ z * (FRAME / 2 - 1) / reach * UNIT
                whole[:3, 3] = (column + (k + .5) * FRAME) * UNIT, (row + (i // AROUND + .5) * FRAME) * UNIT, 0
                thing.matrix_basis = Matrix(whole)
            far_place += 1
        print(f"MADE {name}: {about[name]}", flush=True)
    print(f"SHEET used up to {sheet.y + sheet.row} of {SHEET}", flush=True)

    scene = bpy.context.scene
    eye = bpy.data.objects.new("eye", bpy.data.cameras.new("eye"))
    scene.collection.objects.link(eye)
    eye.data.type, eye.data.ortho_scale, eye.data.clip_end = "ORTHO", SHEET * UNIT, 1000
    eye.location = (SHEET * UNIT / 2, SHEET * UNIT / 2, 400)
    scene.camera = eye
    scene.render.engine = "CYCLES"
    cards = bpy.context.preferences.addons["cycles"].preferences
    cards.compute_device_type = "METAL"
    cards.get_devices()
    for d in cards.devices:
        d.use = d.type != "CPU"
    scene.cycles.device = "GPU"
    scene.cycles.use_denoising = False
    scene.cycles.transparent_max_bounces = 32
    scene.cycles.max_bounces = 0
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = SHEET
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    shoot(OUT / "near_base.png", near, "base")
    shoot(OUT / "far_base.png", far, "base")
    shoot(OUT / "far_normal.png", far, "normal")
    light.save(OUT / "near.npz")
    (OUT / "about.json").write_text(json.dumps({"up": UP, "around": AROUND, "frame": FRAME / SHEET, "plants": about}, indent=1))
    print("DONE", flush=True)


main()

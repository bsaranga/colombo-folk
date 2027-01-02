"""Light versions of a detailed building: simple shapes, the detail baked onto them, and one .glb for each distance.

A file holds everything it needs: the building, its flag with a movement that repeats, and pictures that stay compressed
on the graphics card (KTX2). It is plain glTF 2.0, so three.js reads it with GLTFLoader and KTX2Loader."""
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "library")]
import baking  # noqa: E402
from shaping import Part, sweep  # noqa: E402

FINER = 2                                                     # pictures are baked this many times larger, and then made smaller


# --- shapes -------------------------------------------------------------------------------------
def plate(part, at, u0, u1, z0, z1, v=0.0):
    part.face([at(u0, v, z0), at(u1, v, z0), at(u1, v, z1), at(u0, v, z1)], "")


def floor(part, x0, x1, y0, y1, z):
    part.face([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], "")


def facing(part, pts, way):
    """A flat face that looks this way."""
    a, b, c = (Vector(p) for p in pts[:3])
    part.face(pts if (b - a).cross(c - a).dot(Vector(way)) > 0 else pts[::-1], "")


def sheet(part, pts):
    facing(part, pts, (0, 0, 1))


def arc(middle, half, spring, steps):
    return [(middle - half * math.cos(t), spring + half * math.sin(t)) for t in np.linspace(0, math.pi, steps + 1)]


def pierced(part, at, u0, u1, z0, z1, arches, steps, v=0.0, way=1):
    """One side of a wall with arches that stand on its foot: [(middle, half the width, where the arch starts)]. way: -1 for its inner side."""
    line = [(u0, z0)]
    for middle, half, spring in sorted(arches):
        line += [(middle - half, z0), *arc(middle, half, spring, steps), (middle + half, z0)]
    line += [(u1, z0), (u1, z1), (u0, z1)]
    for corners in tessellate_polygon([[Vector((u, z, 0)) for u, z in line]]):
        (a, b), (c, d), (e, f) = pts = [line[i] for i in corners]
        size = (c - a) * (f - b) - (e - a) * (d - b)
        if abs(size) > 1e-6:
            part.face([at(u, v, z) for u, z in pts[::1 if size * way > 0 else -1]], "")


def lining(part, at, arch, z0, deep, steps):
    """The thickness of the wall inside an arch. Without steps only its straight sides."""
    middle, half, spring = arch
    line = [(middle - half, z0), *(arc(middle, half, spring, steps) if steps else [(middle - half, spring), (middle + half, spring)]), (middle + half, z0)]
    far = np.cumsum([0, *(math.dist(a, b) for a, b in zip(line[:-1], line[1:]))])
    for i, ((a, b), (c, d)) in enumerate(zip(line[:-1], line[1:])):
        if steps or i != 1:
            part.face([at(a, 0, b), at(a, deep, b), at(c, deep, d), at(c, 0, d)], "", [(far[i], 0), (far[i], deep), (far[i + 1], deep), (far[i + 1], 0)])


def pointed(part, at, middle, half, low, edge, top, front, back):
    """A gable: its front, its back, the two slopes on top, and its sides if it has any."""
    line = [(middle - half, low), (middle + half, low), (middle, top)]
    if edge > low:
        line[2:] = [(middle + half, edge), (middle, top), (middle - half, edge)]
    for v, way in ((front, 1), (back, -1)):
        part.face([at(u, v, z) for u, z in line][::way], "")
    for (a, b), (c, d) in zip(line[1:], line[2:] + line[:1]):
        part.face([at(a, front, b), at(a, back, b), at(c, back, d), at(c, front, d)], "")


def moulding(part, path, profile, z, closed=False):
    """Like sweep() in shaping.py, but each straight piece has its own place on the picture, and the ends stay open."""
    strip, each = Part("strip"), len(profile) - 1
    sweep(strip, path, profile, "", closed, z)
    for n in range(each * (len(path) - (not closed))):
        corners = strip.faces[n]
        part.face([strip.points[i] for i in corners], "", [(strip.uvs[i][0] + 1000 * (n // each), strip.uvs[i][1]) for i in corners])


def simplify(line, off):
    """Leaves out points that a straight line misses by less than this."""
    line = np.asarray(line, float)
    a, b = line[0], line[-1]
    t = np.clip((line - a) @ (b - a) / max((b - a) @ (b - a), 1e-9), 0, 1)
    apart = np.linalg.norm(line - a - t[:, None] * (b - a), axis=1)
    i = int(apart.argmax())
    return [a, b] if apart[i] < off else simplify(line[:i + 1], off)[:-1] + simplify(line[i:], off)


# --- objects ------------------------------------------------------------------------------------
def made(part, material=None, sharp=1.0):
    """A part as an object. Its faces already look outwards."""
    mesh = bpy.data.meshes.new(part.name)
    mesh.from_pydata(part.points, [], part.faces)
    mesh.polygons.foreach_set("use_smooth", part.round)
    mesh.uv_layers.new(name="UVMap").uv.foreach_set("vector", (np.array(part.uvs, np.float32) * sharp).ravel())
    o = bpy.data.objects.new(part.name, mesh)
    bpy.context.scene.collection.objects.link(o)
    if material:
        mesh.materials.append(material)
    return o


def unseen(o):
    """The baking can look at it, but it casts no shade on anything."""
    o.visible_diffuse = o.visible_glossy = o.visible_shadow = o.visible_transmission = False


def weld(o, edges=True):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=.0008)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    if edges:
        o.data.set_sharp_from_angle(angle=math.radians(62))


def drop(mesh, gone):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in np.nonzero(gone)[0]], context="FACES")
    bm.to_mesh(mesh)
    bm.free()


def copy(name, new=None):
    """A copy as a plain mesh. Without a new name it takes the place of the original."""
    o = bpy.data.objects[name]
    mesh = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()), preserve_all_data_layers=True, depsgraph=bpy.context.evaluated_depsgraph_get())
    out = bpy.data.objects.new(new or name, mesh)
    out.matrix_world = o.matrix_world
    bpy.context.scene.collection.objects.link(out)
    if not new:
        bpy.data.objects.remove(o)
        out.name = name
    return out


class Flag:
    """A light flag. Its movement is a mix of a few shapes, in amounts that change with every frame and come back to where they began."""
    def __init__(self, file, long, tall, squares, count, matrix, flat_at):
        frames = np.load(file)["tenths"].astype(float) / 10000
        self.across, self.down = squares
        rows, columns = 17, 33
        frames = frames.reshape(len(frames), rows, columns, 3)
        du, dv = np.gradient(frames, axis=2), np.gradient(frames, axis=1)
        normal = np.cross(dv, du)                             # looks the same way as the faces below
        normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
        pick = lambda a: self._at(self._at(a, 2, np.linspace(0, columns - 1, self.across + 1)), 1, np.linspace(0, rows - 1, self.down + 1)).reshape(len(a), -1, 3)
        at, normal = pick(frames), pick(normal)
        turn = np.array(matrix)
        at, normal = at @ turn[:3, :3].T + turn[:3, 3], normal @ turn[:3, :3].T
        self.at, self.normal = at.mean(0), normal.mean(0)
        apart = (at - self.at).reshape(len(at), -1)
        u, s, v = np.linalg.svd(apart, full_matrices=False)
        size = np.abs(u[:, :count]).max(0)                    # amounts from -1 to 1
        self.amounts, self.shapes = u[:, :count] / size, (v[:count] * (s[:count] * size)[:, None]).reshape(count, -1, 3)
        self.tilts = np.linalg.lstsq(self.amounts, (normal - self.normal).reshape(len(at), -1), rcond=None)[0].reshape(count, -1, 3)
        missed = np.linalg.norm(self.at + np.tensordot(self.amounts, self.shapes, 1) - at, axis=-1)
        print(f"FLAG {2 * self.across * self.down} triangles, {count} shapes: {missed.mean() * 100:.1f} cm off on average, {missed.max() * 100:.0f} cm at most")
        i, j = np.meshgrid(np.arange(self.across + 1), np.arange(self.down + 1))
        self.spots = np.stack([i.ravel() * long / self.across, j.ravel() * tall / self.down], 1)
        part, a = Part("flag"), self.across + 1
        self.faces = [(k + a, k + a + 1, k + 1, k) for j in range(self.down) for k in range(j * a, j * a + self.across)]
        for f in self.faces:
            part.face([(flat_at[0] + self.spots[k][0], flat_at[1], flat_at[2] - self.spots[k][1]) for k in f], "", [(self.spots[k][0], -self.spots[k][1]) for k in f])
        self.flat = made(part, sharp=2.5)
        weld(self.flat)

    @staticmethod
    def _at(a, axis, where):
        low = np.minimum(where.astype(int), a.shape[axis] - 2)
        t = (where - low).reshape([-1 if i == axis else 1 for i in range(a.ndim)])
        return np.take(a, low, axis) * (1 - t) + np.take(a, low + 1, axis) * t

    def arrays(self, middle):
        """(places, normals, places on the picture, corners), and the shapes that are mixed in."""
        mesh, at = self.flat.data, np.zeros((len(self.at), 2))
        uv, index = baking.uv_of(mesh), []
        co = np.array([v.co for v in mesh.vertices])
        co -= co.min(0) * (1, 0, 0) + co.max(0) * (0, 0, 1)
        which = [int(np.linalg.norm(self.spots - (x, -z), axis=1).argmin()) for x, _, z in co]
        for p in mesh.polygons:
            for k in p.loop_indices:
                at[which[mesh.loops[k].vertex_index]] = uv[k]
            index += [which[i] for i in p.vertices]
        return (self.at - middle, self.normal / np.linalg.norm(self.normal, axis=1, keepdims=True), at, np.array(index)), self.shapes, self.tilts


# --- pictures -----------------------------------------------------------------------------------
def arrange(objects, size):
    """Finds every surface a place on the picture. Returns pixels for each metre, at a sharpness of 1."""
    baking.select(objects)
    before = sum(_flat(o) for o in objects)
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(margin=1.6 / size, margin_method="FRACTION", rotate=True, rotate_method="CARDINAL", scale=True, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")
    after = sum(_flat(o) for o in objects)
    return math.sqrt(after / before) * size, after


def _flat(o):
    uv = baking.uv_of(o.data)
    first = np.array([p.loop_start for p in o.data.polygons])
    a, b, c = uv[first], uv[first + 1], uv[first + 2]
    return np.abs(np.cross(b - a, c - a)).sum() / 2


def ready(m):
    """Lets the baking see colour, roughness and metal by themselves."""
    tree = m.node_tree
    shader = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not shader:
        return
    source = lambda name: shader.inputs[name].links[0].from_socket if shader.inputs[name].links else shader.inputs[name].default_value
    mix = tree.nodes.new("ShaderNodeCombineColor")
    mix.inputs[0].default_value = 1
    for i, name in ((1, "Roughness"), (2, "Metallic")):
        value = source(name)
        if hasattr(value, "links"):
            tree.links.new(value, mix.inputs[i])
        else:
            mix.inputs[i].default_value = value
    base = source("Base Color")
    baking.switchable(m, shader.outputs[0], base if hasattr(base, "links") else tuple(base)[:3], mix.outputs[0])


def smaller(a, times, cover=None):
    """Averages squares of pixels; only those that were hit count."""
    h, w, n = a.shape
    squares = lambda x: x.reshape(h // times, times, w // times, times, -1).sum((1, 3))
    weight = np.ones((h, w, 1)) if cover is None else cover + 1e-4
    return squares(a * weight) / squares(weight)


def bake(versions, bakes):
    """Bakes the detailed model onto all versions at once, as most of the time goes into getting it ready. Returns the raw pictures of each."""
    pairs, pictures, scene = [], [], bpy.context.scene
    for v in versions:
        v.surface = bpy.data.materials.new(f"target {v.size}")
        v.surface.use_nodes = True
        v.surface.node_tree.nodes.active = v.surface.node_tree.nodes.new("ShaderNodeTexImage")
    for kind, (sources, away, reach) in bakes.items():
        copies = []
        for v in versions:
            for o in [o for k, o in v.parts if k == kind] + ([v.flag.flat] if kind == "flag" else []):
                copies.append(o.copy())
                copies[-1].data = o.data.copy()
                copies[-1].data.materials.clear()
                copies[-1].data.materials.append(v.surface)
                scene.collection.objects.link(copies[-1])
        if copies:
            pairs.append(([bpy.data.objects[n] for n in sources], baking.join(copies, f"{kind} together") if len(copies) > 1 else copies[0], away, reach))
    baking.SWITCHES.clear()
    for m in bpy.data.materials:
        if m.node_tree and m.users:
            ready(m)
    baking.get_ready([p[1] for p in pairs] + [o for v in versions for o in v.objects])
    bpy.context.scene.world.light_settings.distance = 3      # metres in which things shade each other: more would make verandahs black
    raw = [{} for _ in versions]
    for kind, how, samples in baking.KINDS:
        pictures = []
        for v in versions:
            image = bpy.data.images.new(kind, v.size * FINER, v.size * FINER, float_buffer=True, alpha=True)
            image.colorspace_settings.name = "Non-Color"
            v.surface.node_tree.nodes.active.image = image
            pictures.append(image)
        baking.show_as(kind if how == "EMIT" else "real")
        scene.cycles.samples = samples
        for i, (sources, target, away, reach) in enumerate(pairs):
            baking.select([*sources, target], target)
            bpy.ops.object.bake(type=how, use_selected_to_active=True, cage_extrusion=away, max_ray_distance=reach, margin=0, use_clear=i == 0, normal_space="TANGENT")
        for image, maps in zip(pictures, raw):
            data = np.empty(image.size[0] * image.size[1] * 4, np.float32)
            image.pixels.foreach_get(data)
            maps[kind] = data.reshape(image.size[1], image.size[0], 4)[::-1, :, :3]
            bpy.data.images.remove(image)
        print(f"BAKED {kind} {time.time() - baking.started:.0f} s", flush=True)
    return raw


def finish(maps, shade):
    """From what was baked to the pictures that are saved: colour, normals, and shade with roughness and metal. shade: how much of the shade goes into the colour."""
    cover = (maps["cover"][..., :1] > .5) * 1.0
    normal = maps["normal"].copy()
    normal[normal[..., 2] < .55] = .5, .5, 1                                       # seen from its side, or nothing there
    small = {kind: smaller(a.astype(float), FINER, None if kind == "cover" else cover) for kind, a in (maps | {"normal": normal}).items()}
    baking.fill(small, len(cover) // FINER)
    ao, pale = np.clip(small["shade"][..., :1], 0, 1), small["base"].mean(2, keepdims=True).clip(0, 1)
    # Light that bounces around in an arch also lights it, and more so if the walls are pale (Jimenez and others, "Practical Realtime Strategies for Accurate Indirect Occlusion")
    ao = np.maximum(ao, ((ao * (2.0404 * pale - .3324) - 4.7951 * pale + .6417) * ao + 2.7552 * pale + .6903) * ao).clip(0, 1)
    base = baking.srgb(np.clip(small["base"] * (1 - shade + shade * ao), 0, 1))
    n = small["normal"] * 2 - 1
    n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6)
    return {"base": base, "normal": n / 2 + .5, "orm": np.dstack([ao, small["rough"][..., 1:]])}


def tool():
    found = os.environ.get("BASISU") or shutil.which("basisu")
    if not found:
        sys.exit("basisu is missing: brew install basis_universal")
    return found


def compress(kind, picture, folder):
    """A picture as KTX2, with smaller copies for further away. Colours as ETC1S, which is smallest; normals as UASTC, which is truer."""
    png, out = folder / f"{kind}.png", folder / f"{kind}.ktx2"
    h, w = picture.shape[:2]
    image = bpy.data.images.new(kind, w, h, alpha=False)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(np.dstack([np.clip(picture, 0, 1), np.ones((h, w))])[::-1].ravel().astype(np.float32))
    image.file_format = "PNG"
    image.save(filepath=str(png))
    how = {"base": ["-srgb", "-mip_srgb", "-q", "255", "-comp_level", "3"], "orm": ["-linear", "-mip_linear", "-q", "192", "-comp_level", "3"],
           "normal": ["-uastc", "-uastc_level", "2", "-uastc_rdo_l", "1", "-normal_map", "-mip_linear", "-mip_renorm", "-ktx2_zstandard_level", "19"]}[kind]
    done = subprocess.run([tool(), "-ktx2", *how, "-mipmap", "-mip_clamp", "-file", str(png), "-output_file", str(out)], capture_output=True, text=True)
    if done.returncode or not out.exists():
        sys.exit(f"basisu failed: {done.stdout[-800:]} {done.stderr[-400:]}")
    return out.read_bytes()


# --- the file -----------------------------------------------------------------------------------
def arrays(objects, middle):
    """(places, normals, places on the picture, corners) of all objects together, each corner only once."""
    rows = []
    for o in objects:
        mesh = o.data
        n, at, where = len(mesh.loops), np.empty(len(mesh.vertices) * 3, np.float32), np.empty(len(mesh.loops), np.int32)
        normal = np.empty(n * 3, np.float32)
        mesh.vertices.foreach_get("co", at)
        mesh.loops.foreach_get("vertex_index", where)
        mesh.corner_normals.foreach_get("vector", normal)
        rows.append(np.hstack([at.reshape(-1, 3)[where] - middle, normal.reshape(-1, 3), baking.uv_of(mesh)]))
    rows = np.round(np.vstack(rows), 5)
    unique, index = np.unique(rows, axis=0, return_inverse=True)
    order = np.argsort(np.unique(index, return_index=True)[1])                     # in the order of use, which is quicker to draw
    again = np.empty(len(order), int)
    again[order] = np.arange(len(order))
    unique = unique[order]
    return unique[:, :3], unique[:, 3:6], unique[:, 6:], again[index.ravel()]


class Glb:
    def __init__(self):
        self.data, self.views, self.accessors = bytearray(), [], []

    def view(self, raw, **more):
        while len(self.data) % 4:
            self.data.append(0)
        self.views.append({"buffer": 0, "byteOffset": len(self.data), "byteLength": len(raw), **more})
        self.data.extend(raw)
        return len(self.views) - 1

    def store(self, a, kind, component, target=None, normalized=False, limits=False):
        a = np.ascontiguousarray(a)
        view = self.view(a.tobytes(), **({"target": target} if target else {}), **({"byteStride": a.strides[0]} if target == 34962 else {}))
        self.accessors.append({"bufferView": view, "componentType": component, "count": len(a), "type": kind, **({"normalized": True} if normalized else {}),
                               **({"min": np.atleast_1d(a.min(0)).tolist(), "max": np.atleast_1d(a.max(0)).tolist()} if limits else {})})
        return len(self.accessors) - 1

    def places(self, a):
        return self.store(_up(a).astype("<f4"), "VEC3", 5126, 34962, limits=True)

    def normals(self, a):
        out = np.zeros((len(a), 4), np.int8)                  # three bytes, padded to four
        out[:, :3] = np.round(np.clip(_up(a), -1, 1) * 127)
        return self.store(out, "VEC3", 5120, 34962, normalized=True)

    def mesh(self, name, shape, material, targets=()):
        at, normal, uv, index = shape
        uv = np.round(np.clip(np.column_stack([uv[:, 0], 1 - uv[:, 1]]), 0, 1) * 65535).astype("<u2")
        out = {"attributes": {"POSITION": self.places(at), "NORMAL": self.normals(normal), "TEXCOORD_0": self.store(uv, "VEC2", 5123, 34962, normalized=True)},
               "indices": self.store(index.astype("<u2"), "SCALAR", 5123, 34963), "material": material}
        if len(targets):
            out["targets"] = [{"POSITION": self.places(p), "NORMAL": self.store(_up(n).astype("<f4"), "VEC3", 5126, 34962)} for p, n in targets]
        return {"name": name, "primitives": [out], **({"weights": [0] * len(targets)} if len(targets) else {})}


def _up(a):
    return np.column_stack([a[:, 0], a[:, 2], -a[:, 1]])      # glTF has y up


class Version:
    """The building for one distance: its shapes, and their places on a picture."""
    def __init__(self, shapes, flag, size, simple, round_=()):
        """simple: one picture, with all shade in its colours. round_: the kinds of shapes that have no edges."""
        self.flag, self.size, self.simple = flag, size, simple
        self.parts = [(kind, made(p, sharp=sharp)) for (kind, sharp), p in shapes.items()]
        for kind, o in self.parts:
            weld(o, kind not in round_)
        self.objects = [o for _, o in self.parts] + [flag.flat]
        self.triangles = sum(len(o.data.polygons) for o in self.objects)
        print(f"SHAPES {self.triangles} triangles: " + ", ".join(f"{k} {sum(len(o.data.polygons) for kind, o in self.parts if kind == k)}" for k in sorted({k for k, _ in self.parts})), flush=True)

    def arrange(self):
        sharp, used = arrange(self.objects, self.size)
        print(f"PICTURE {self.size} pixels, {used:.0%} used, {sharp:.1f} pixels for each metre", flush=True)

    def write(self, file, name, maps, middle, extras):
        """middle: the point that becomes the middle of the model."""
        middle, g, pictures = np.array(middle), Glb(), {}
        solid = arrays([o for _, o in self.parts], middle)
        waving, shapes, tilts = self.flag.arrays(middle)
        meshes = [g.mesh(name, solid, 0), g.mesh("flag", waving, 1, list(zip(shapes, tilts)))]
        amounts = np.vstack([self.flag.amounts, self.flag.amounts[:1]])            # the last moment is the first again
        times, values = g.store((np.arange(len(amounts)) / 24).astype("<f4"), "SCALAR", 5126, limits=True), g.store(amounts.ravel().astype("<f4"), "SCALAR", 5126)
        with tempfile.TemporaryDirectory() as folder:
            for kind in ("base",) if self.simple else ("base", "orm", "normal"):
                raw = compress(kind, maps[kind], Path(folder))
                pictures[kind] = g.view(raw)
                print(f"PICTURE {file.stem} {kind} {len(raw) / 1024:.0f} KB")
        index = {kind: {"index": i} for i, kind in enumerate(pictures)}
        surface = {"pbrMetallicRoughness": {"baseColorTexture": index["base"], **({"roughnessFactor": .85, "metallicFactor": 0} if self.simple else {"metallicRoughnessTexture": index["orm"]})}}
        if not self.simple:
            surface |= {"normalTexture": index["normal"], "occlusionTexture": index["orm"]}
        while len(g.data) % 4:
            g.data.append(0)
        head = {
            "asset": {"version": "2.0", "generator": "colombo-commons light.py"},
            "extensionsUsed": ["KHR_mesh_quantization", "KHR_texture_basisu"], "extensionsRequired": ["KHR_mesh_quantization", "KHR_texture_basisu"],
            "scene": 0, "scenes": [{"nodes": [0]}],
            "nodes": [{"name": name, "mesh": 0, "children": [1], "extras": {**extras, "triangles": self.triangles}}, {"name": "flag", "mesh": 1}],
            "meshes": meshes, "materials": [{"name": name, **surface}, {"name": f"{name}-flag", "doubleSided": True, **surface}],
            "animations": [{"name": "wave", "samplers": [{"input": times, "output": values, "interpolation": "LINEAR"}], "channels": [{"sampler": 0, "target": {"node": 1, "path": "weights"}}]}],
            "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
            "textures": [{"sampler": 0, "extensions": {"KHR_texture_basisu": {"source": i}}} for i in range(len(pictures))],
            "images": [{"name": f"{name} {kind}", "mimeType": "image/ktx2", "bufferView": view} for kind, view in pictures.items()],
            "accessors": g.accessors, "bufferViews": g.views, "buffers": [{"byteLength": len(g.data)}]}
        text = json.dumps(head, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(g.data)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(g.data), b"BIN\0") + bytes(g.data))
        print(f"WROTE {file.name} {file.stat().st_size / 1024:.0f} KB, {self.triangles} triangles, {len(solid[0]) + len(waving[0])} corners")

    def write_index(self, file, name, level, about):
        """Tells the viewer that this building is there."""
        index = json.loads(file.read_text()) if file.exists() else {"buildings": {}}
        before = index["buildings"].get(name, {}).get("triangles", {})
        index["buildings"][name] = {**about, "triangles": {k: self.triangles if k == level else before[k] for k in about["levels"] if k == level or k in before}}
        file.write_text(json.dumps(index, indent=1) + "\n")

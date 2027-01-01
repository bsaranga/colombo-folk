"""Makes light versions of the free models in models.json, for three distances, with the detail baked in.

    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 --python bake.py
    ... -- --quick        half size and few samples

out:  ../../viewer/library/props.glb                          every model as <name>-near, -mid and -far
      ../../viewer/library/props_{base,normal,orm}.*          one set of pictures for all of them
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
sys.dont_write_bytecode = True
from baking import OUT, bake, get_ready, join, save, select, uv_of
from source import bring

QUICK = "--quick" in sys.argv
SIZE = (1024, 1024) if QUICK else (2048, 2048)
# Per level: share of the triangles, share of the picture's detail, and which loose bits are too small to keep, as part of the whole.
LEAF = .03, .2                            # width and length of a leaf's patch, as part of a whole plant
LEVELS = {"near": (1, 1, .03), "mid": (.36, .5, .08), "far": (.08, .3, .12)}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
models = json.loads((HERE / "models.json").read_text())


def box_around(points):
    """The smallest of a few boxes around points: (size, middle, directions, half lengths)."""
    middle, best = points.mean(0), None
    for axes in (np.eye(3), np.linalg.svd(points - middle, full_matrices=False)[2]):
        if np.linalg.det(axes) < 0:
            axes = -axes
        at = (points - middle) @ axes.T
        low, high = at.min(0), at.max(0)
        size = np.prod(high - low)
        if best is None or size < best[0] * .98:
            best = size, middle + (low + high) / 2 @ axes, axes, (high - low) / 2
    return best


def pieces(bm):
    """Everything that hangs together."""
    seen = set()
    for first in list(bm.verts):
        if first in seen:
            continue
        piece, todo = [], [first]
        seen.add(first)
        while todo:
            v = todo.pop()
            piece.append(v)
            for e in v.link_edges:
                w = e.other_vert(v)
                if w not in seen:
                    seen.add(w)
                    todo.append(w)
        yield piece


def add_box(bm, layer, middle, axes, half):
    """A box, unfolded in one piece: its four long sides, with the ends at one of them."""
    order = np.argsort(-half)
    axes, half = axes[order], half[order]
    if np.linalg.det(axes) < 0:
        axes[2] = -axes[2]
    corner = {(i, j, k): bm.verts.new((middle + (np.array([i, j, k]) * half) @ axes).tolist()) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)}
    long, wide, deep = half * 2
    long = long if long < .4 else .4 * math.sqrt(long / .4)                            # long bars look the same all along
    y = [0, wide, wide + deep, 2 * wide + deep, 2 * wide + 2 * deep]
    for n, ((j, k), (l, m)) in enumerate((((-1, 1), (1, 1)), ((1, 1), (1, -1)), ((1, -1), (-1, -1)), ((-1, -1), (-1, 1)))):
        face = bm.faces.new([corner[-1, j, k], corner[1, j, k], corner[1, l, m], corner[-1, l, m]])
        for loop, uv in zip(face.loops, ((0, y[n]), (long, y[n]), (long, y[n + 1]), (0, y[n + 1]))):
            loop[layer].uv = uv
    for i, x0, x1 in ((-1, 0, -deep), (1, long, long + deep)):
        face = bm.faces.new([corner[i, -1, 1], corner[i, 1, 1], corner[i, 1, -1], corner[i, -1, -1]][::-i])
        for loop, uv in zip(face.loops, ((x0, 0), (x0, wide), (x1, wide), (x1, 0))[::-i]):
            loop[layer].uv = uv


def add_leaf(bm, layer, mark, number, points, bends=2, wider=1):
    """A narrow leaf as a bent ribbon that ends in a point. All leaves share a few pictures."""
    middle = points.mean(0)
    axis = np.linalg.svd(points - middle, full_matrices=False)[2]
    along, across = (points - middle) @ axis[0], axis[1]
    cuts = np.linspace(along.min(), along.max(), bends + 2)
    rows, wide = [], np.ptp((points - middle) @ across) * wider
    for i, t in enumerate(cuts):
        near = points[np.abs(along - t) <= (cuts[1] - cuts[0]) * .55]
        c, w = near.mean(0), np.ptp((near - middle) @ across) / 2 * wider
        end = points[along.argmin() if i == 0 else along.argmax()]
        rows.append((end, wide * .12) if i == 0 else (end, 0) if i == bends + 1 else (c, w))
    at = [[bm.verts.new((c + s * w * across).tolist()) for s in ((-1, 1) if w else (0,))] for c, w in rows]
    for i in range(bends + 1):
        a, b = at[i], at[i + 1]
        face = bm.faces.new([a[0], a[1], *b[::-1]])
        spots = [(-rows[i][1], cuts[i]), (rows[i][1], cuts[i]), *([(rows[i + 1][1], cuts[i + 1]), (-rows[i + 1][1], cuts[i + 1])] if len(b) > 1 else [(0, cuts[i + 1])])]
        face[mark] = 1
        for loop, (u, v) in zip(face.loops, spots):            # every leaf fills the same patch, far away from everything else
            loop[layer].uv = 100 + number + u / wide * LEAF[0], (v - cuts[0]) / (cuts[-1] - cuts[0]) * LEAF[1]


def melt(o, target):
    count = sum(len(p.vertices) - 2 for p in o.data.polygons)
    if count > target:
        select([o])
        m = o.modifiers.new("melt", "DECIMATE")
        m.ratio, m.use_collapse_triangulate = target / count, True
        bpy.ops.object.modifier_apply(modifier="melt")


OUTWARDS = [Vector((math.sqrt(1 - z * z) * math.cos(i * 2.39996), math.sqrt(1 - z * z) * math.sin(i * 2.39996), z)) for i in range(96) for z in ((2 * i + 1) / 96 - 1,)]


def drop_hidden(mesh):
    """Take away faces from which no straight line leads outside, such as the inner wall of a cask, and turn those that face the wrong way."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    tree = BVHTree.FromBMesh(bm)
    bm.faces.ensure_lookup_table()

    def ways_out(f, side):
        start = f.calc_center_median() + f.normal * .002 * side
        return sum(d.dot(f.normal) * side > .08 and tree.ray_cast(start, d)[0] is None for d in OUTWARDS)

    ways = [(ways_out(f, 1), ways_out(f, -1)) for f in bm.faces]
    seen = {f for f, (a, b) in zip(bm.faces, ways) if a or b}
    for _ in range(2):                                    # and what is next to them, such as the end of a gun barrel
        seen |= {g for f in seen for e in f.edges for g in e.link_faces}
    turned = [f for f, (a, b) in zip(bm.faces, ways) if b > a]
    hidden = [f for f in bm.faces if f not in seen]
    bmesh.ops.reverse_faces(bm, faces=turned)
    bmesh.ops.delete(bm, geom=hidden, context="FACES")
    bm.to_mesh(mesh)
    bm.free()


def outline(heavy, name, target):
    """The simplest shape: a tight wrapping."""
    bm = bmesh.new()
    for spot in np.unique(np.round([v.co for v in heavy.data.vertices], 2), axis=0).tolist():
        bm.verts.new(spot)
    made = bmesh.ops.convex_hull(bm, input=bm.verts)
    bmesh.ops.delete(bm, geom=list({v for v in made["geom_interior"] + made["geom_unused"] if isinstance(v, bmesh.types.BMVert)}), context="VERTS")
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    o = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(o)
    melt(o, target)
    unfold(o)
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), bool))
    mesh.set_sharp_from_angle(angle=math.radians(60))
    return o


def unfold(o):
    """Lay the faces out flat, at their real size."""
    mesh = o.data
    mesh.uv_layers.new(name="UVMap")
    select([o])
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(72), island_margin=0, area_weight=.6, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = uv_of(mesh)
    flat = sum(abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(c, np.roll(c, -1, 0)))) / 2 for c in (uv[list(p.loop_indices)] for p in mesh.polygons))
    mesh.uv_layers[0].uv.foreach_set("vector", (uv * math.sqrt(sum(p.area for p in mesh.polygons) / flat)).ravel().astype(np.float32))


def lighten(heavy, name, target, ignore, leaves=False, shell=()):
    """A light mesh over a heavy one whose largest side is 1: slats and bars become plain boxes, narrow leaves
    ribbons, and the rest melts down. Nothing if that takes far more triangles than wanted."""
    bm = bmesh.new()
    bm.from_mesh(heavy.data)
    for layer in list(bm.loops.layers.uv):
        bm.loops.layers.uv.remove(layer)
    woven = [f for f in bm.faces if heavy.data.materials[f.material_index].name.startswith(tuple(shell))]
    if woven:                                             # of wickerwork only the outline: the weave gets baked on
        spots = np.unique(np.round([v.co for f in woven for v in f.verts], 3), axis=0)
        bmesh.ops.delete(bm, geom=woven, context="FACES")
        made = bmesh.ops.convex_hull(bm, input=[bm.verts.new(p) for p in spots.tolist()])
        bmesh.ops.delete(bm, geom=list({v for v in made["geom_interior"] + made["geom_unused"] if isinstance(v, bmesh.types.BMVert)}), context="VERTS")
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=.0003)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=.0002)
    bmesh.ops.split_edges(bm, edges=[e for e in bm.edges if len(e.link_faces) > 2])           # boards that touch are not one piece
    boxes, blades, gone, coarse = [], [], [], ignore > LEVELS["near"][2]
    for piece in pieces(bm):
        points, faces = np.array([v.co for v in piece]), {f for v in piece for f in v.link_faces}
        space, middle, axes, half = box_around(points)
        small, medium, large = sorted(half * 2)
        area = sum(f.calc_area() for f in faces)
        along = sum(f.calc_area() for f in faces if np.abs(axes @ np.array(f.normal)).max() > .96)
        whole = 2 * (small * medium + medium * large + small * large)
        if np.linalg.norm(half) * 2 < ignore or not faces:
            pass
        elif leaves and len(faces) < 90 and large > medium * 4:
            blades.append(points)
        elif along > area * .8 and .6 < area / whole < 1.6 or medium < .025 and large > medium * 4 and .5 < area / whole < 1.4:      # with a thin bar, round or square makes no difference
            boxes.append((middle, axes, half * (1 if along > area * .8 else .9)))
        else:
            continue
        gone += piece
    bmesh.ops.delete(bm, geom=gone, context="VERTS")
    mark = bm.faces.layers.int.new("leaf")
    rest = sum(len(f.verts) - 2 for f in bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    o = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(o)
    if rest:
        room = max(target - 12 * len(boxes) - 5 * len(blades), target * .5)
        if not leaves:
            melt(o, max(room, 5000))
            drop_hidden(mesh)
        melt(o, room)
        unfold(o)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    layer, mark = bm.loops.layers.uv.verify(), bm.faces.layers.int["leaf"]
    for box in boxes:
        add_box(bm, layer, *box)
    for i, points in enumerate(blades[::2] if coarse else blades):                         # from afar, half the leaves, but wider
        add_leaf(bm, layer, mark, i % 12, points, *((1, 1.7) if coarse else ()))
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    if coarse and len(mesh.polygons) > target * 1.7:
        bpy.data.objects.remove(o)
        return None
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), bool))
    mesh.set_sharp_from_angle(angle=math.radians(60))
    return o


def cards(name, size, kind):
    """Flat cut-outs. fence: one; plant: three upright ones and a level one; else front, side and top."""
    bm = bmesh.new()
    layer = bm.loops.layers.uv.new("UVMap")
    x, y, z = size
    upright = [(0, x)] if kind == "fence" else [(math.pi * i / 3, max(x, y)) for i in range(3)] if kind == "plant" else [(0, x), (math.pi / 2, y)]
    sheets = [([(-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, 0, z), (-w / 2, 0, z)], Matrix.Rotation(turn, 4, "Z"), w, z) for turn, w in upright]
    if kind != "fence":
        sheets.append(([(-x / 2, -y / 2, 0), (x / 2, -y / 2, 0), (x / 2, y / 2, 0), (-x / 2, y / 2, 0)], Matrix.Translation((0, 0, z * (.65 if kind == "plant" else .5))), x, y))
    for corners, turn, w, h in sheets:
        face = bm.faces.new([bm.verts.new(turn @ Vector(c)) for c in corners])
        for loop, uv in zip(face.loops, ((0, 0), (w, 0), (w, h), (0, h))):
            loop[layer].uv = uv
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    o = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(o)
    return o


heavy, light, flat, facts = [], [], [], {}
for i, (name, m) in enumerate(models.items()):
    big, size = bring(name, m["id"], m.get("turn", 0))
    whole = max(size)
    big.data.transform(Matrix.Scale(1 / whole, 4))        # everything is baked at the same size
    counts = {"original": sum(len(p.vertices) - 2 for p in big.data.polygons)}
    spot = Vector((i % 5 * 4, i // 5 * 4, 0))
    for level, (part, share, ignore) in LEVELS.items():
        detail = share * whole ** .5 * m.get("detail", 1)            # large things get more pixels, but small ones are looked at from closer by
        look, target, o = m.get("afar"), round(m["triangles"] * m.get(level, part)), None
        if level == "near" or look != "fence" and (level == "mid" or look == "melt"):
            o = lighten(big, f"{name}-{level}", target, ignore, look == "plant", m.get("shell", ()))
        if not o and look == "solid":
            o = outline(big, f"{name}-{level}", max(target, 36))
        if not o:
            o = cards(f"{name}-{level}", size / whole, look)
            detail *= 1.4
        (flat if len(o.data.polygons) < 5 else light).append(o)
        o.data.uv_layers[0].uv.foreach_set("vector", (uv_of(o.data) * detail).ravel())
        o.location = spot
        counts[level] = sum(len(p.vertices) - 2 for p in o.data.polygons)
    big.location = spot
    heavy.append(big)
    facts[name] = whole, m, counts
    print(f"MODEL {name:10} {whole:5.2f} m  " + "  ".join(f"{k} {v}" for k, v in counts.items()), flush=True)

everything = light + flat
for leaves_too in (False, True):                          # first all but the leaves, so that only leaves lie on top of each other
    select(everything)
    for o in everything:
        leaf = np.zeros(len(o.data.polygons), np.int32)
        if "leaf" in o.data.attributes:
            o.data.attributes["leaf"].data.foreach_get("value", leaf)
        o.data.polygons.foreach_set("select", (leaf == 0) | leaves_too)
    bpy.context.tool_settings.mesh_select_mode = False, False, True
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(margin=3 / 2048, margin_method="FRACTION", rotate=True, scale=leaves_too, merge_overlap=leaves_too, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")



def together(things):
    """One copy of them all: baking one large thing is much faster than many small ones."""
    copies = []
    for o in things:
        copies.append(o.copy())
        copies[-1].data = o.data.copy()
        scene.collection.objects.link(copies[-1])
    return join(copies, "together")


heavy = [join(heavy, "heavy")]
groups = [(heavy, together([o for o in kind if o.name.endswith(level)]), away, reach) for kind, level, away, reach in (
    (light, "near", .025, .07), (light, "mid", .05, .12), (light, "far", .07, .25), (flat, "mid", .5, 1.0), (flat, "far", .5, 1.0))]
get_ready([g[1] for g in groups] + everything)
maps = bake(SIZE, groups, QUICK)
clear = np.zeros(SIZE[::-1], bool)                        # only the flat cut-outs have holes
for o in flat:
    for p in o.data.polygons:
        uv = uv_of(o.data)[list(p.loop_indices)] * SIZE
        (x0, y0), (x1, y1) = np.floor(uv.min(0)).astype(int), np.ceil(uv.max(0)).astype(int)
        clear[SIZE[1] - y1:SIZE[1] - y0, x0:x1] = True
save("props", maps, see_through=clear, spread=12, half=("orm",))

# --- the file ---------------------------------------------------------------------------------------------------
solid, open_ = bpy.data.materials.new("props"), bpy.data.materials.new("props-open")
for o in everything:
    name, level = o.name.rsplit("-", 1)
    o.data.materials.clear()
    o.data.materials.append(open_ if o in flat or facts[name][1].get("afar") == "plant" else solid)      # leaves show both sides
    o.data.transform(Matrix.Scale(facts[name][0], 4))
    o.location = (0, 0, 0)
    o["about"], o["size"], o["original"] = facts[name][1]["about"], round(facts[name][0], 2), facts[name][2]["original"]
select(everything)
bpy.ops.export_scene.gltf(filepath=str(OUT / "props.glb"), use_selection=True, export_extras=True, export_materials="EXPORT", export_yup=True, export_animations=False)
for o in everything:                                      # how sharp each one is, in pixels to the metre
    uv, mesh = uv_of(o.data), o.data
    corners = np.array([uv[list(p.loop_indices)[:3]] for p in mesh.polygons])
    drawn = np.abs(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])).sum() / 2 * SIZE[0] * SIZE[1]
    print(f"SHARP {o.name} {math.sqrt(drawn / sum(p.area for p in mesh.polygons)):.0f} {drawn / 1000:.0f}k")
print(f"WROTE props.glb {(OUT / 'props.glb').stat().st_size / 1024:.0f} KiB")

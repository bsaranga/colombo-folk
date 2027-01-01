"""Bake the detailed parts on to the simple ones.

    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 --python bake.py
    ... -- --quick        half size and few samples, to check a new part
    ... -- --grand        the parts of grand.py, which have a picture of their own
    ... -- --look         also writes look.png: the detailed parts, rendered

out:  ../../viewer/library/kit.json             the simple shapes, trims and facts, for the generator and the gallery
      ../../viewer/library/{kit,trim}_*          base colour, normal, and occlusion/roughness/metal
"""
import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent.parent / "library"), str(HERE.parent.parent / "library" / "models")]
sys.dont_write_bytecode = True
from baking import OUT, bake, get_ready, join, save, select, show_as, started, switchable, uv_of
from parts import PARTS
import grand  # noqa: F401  (adds its parts to PARTS)
from source import bring
from shapes import Part, arch, circle, rect
from trims import LONG, TRIMS

READY = HERE.parent.parent / "library" / "textures" / "ready"
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
QUICK, LOOK = "--quick" in args, "--look" in args
SHEETS = "grand" if "--grand" in args else "kit"                           # which picture to make: one run for each
PARTS = {n: p for n, p in PARTS.items() if p["facts"].get("sheet", "kit") == SHEETS}
KIT, SHEET = (1024, 1024) if QUICK else (2048, 2048), (512, 1024) if QUICK else (1024, 2048)
CARD = .4                                 # the far stand-ins get this share of the detail


def side_by_side(card):
    """Cut every rectangle of a card out of the ones before it: two in the same place would flicker."""
    out = []
    for slot, *new in card:
        x0, x1, z0, z1 = new
        rest = []
        for s, a, b, c, d in out:
            if min(b, x1) - max(a, x0) < 1e-6 or min(d, z1) - max(c, z0) < 1e-6:
                rest.append((s, a, b, c, d))
                continue
            low, high = max(c, z0), min(d, z1)
            rest += [r for r in ((s, a, b, c, low), (s, a, b, high, d), (s, a, max(a, x0), low, high), (s, min(b, x1), b, low, high)) if r[2] - r[1] > 1e-6 and r[4] - r[3] > 1e-6]
        out = [*rest, (slot, *new)]
    return out


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# --- what the detailed parts are made of: a texture, or (colour, roughness, metal) -------------------------
TEXTURED = {"white": "plaster", "paint": "paint", "teak": "teak", "stone": "stone-fine", "tile": "roof-round"}
PLAIN = {"glass": ((.028, .04, .045), .08, 0), "iron": ((.03, .032, .034), .5, .6), "brass": ((.62, .4, .14), .32, 1), "gold": ((.7, .47, .16), .35, .8),
         "dark": ((.02, .018, .016), .9, 0), "enamel": ((.8, .76, .64), .3, 0), "lead": ((.2, .36, .31), .6, .1), "clay": ((.32, .1, .05), .8, 0),
         "glow": ((1, .62, .25), .4, 0), "red cloth": ((.4, .05, .04), .95, 0), "blue cloth": ((.05, .1, .28), .95, 0), "gold cloth": ((.6, .36, .06), .95, 0)}
library = json.loads((READY.parent / "textures.json").read_text())
TILE = {ours: library[theirs]["size"] for ours, theirs in TEXTURED.items()}
MATERIALS = {}


def picture(tree, path, colour):
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(str(path), check_existing=True)
    node.image.colorspace_settings.name = "sRGB" if colour else "Non-Color"
    return node


def make(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    tree, shader = m.node_tree, m.node_tree.nodes["Principled BSDF"]
    link, new = tree.links.new, tree.nodes.new
    if name in TEXTURED:
        base, rough, normal = (picture(tree, READY / f"{TEXTURED[name]}_{kind}.png", kind == "base").outputs["Color"] for kind in ("base", "orm", "normal"))
        bend = new("ShaderNodeNormalMap")
        bend.inputs["Strength"].default_value = .6
        link(normal, bend.inputs["Color"])
        link(bend.outputs["Normal"], shader.inputs["Normal"])
        link(base, shader.inputs["Base Color"])
    else:
        base, r, metal = PLAIN[name]
        rough = (1, r, metal)
        for put, value in (("Base Color", (*base, 1)), ("Roughness", r), ("Metallic", metal)):
            shader.inputs[put].default_value = value
    switchable(m, shader.outputs[0], base, rough)
    MATERIALS[name] = m


for name in [*TEXTURED, *PLAIN]:
    make(name)
SLOTS = ("plain", "joinery", "trim", "walls", "roof", "stone")
SLOT = {s: bpy.data.materials.new(s) for s in SLOTS}


def thing(name, mesh, spot=(0, 0, 0)):
    o = bpy.data.objects.new(name, mesh)
    o.location = spot
    scene.collection.objects.link(o)
    return o


def tag(mesh, number):
    mesh.attributes.new("part", "INT", "FACE").data.foreach_set("value", np.full(len(mesh.polygons), number, np.int32))


# --- the parts: detailed, simple and flat, side by side ---------------------------------------------------------
names = list(PARTS)
spots = {n: Vector((i % 6 * 9, i // 6 * 9, 0)) for i, n in enumerate(names)}
high, low, cards = [], [], []
for i, name in enumerate(names):
    entry, facts = PARTS[name], PARTS[name]["facts"]
    if entry["model"]:
        made, size = bring(name, entry["model"]["id"])
        made.data.transform(Matrix.Scale(entry["model"]["scale"], 4) @ Matrix.Translation((0, -size.y / 2, 0)))         # its back on the wall
        made.location = spots[name]
        high.append(made)
    else:
        detailed = Part(name)
        entry["high"](detailed)
        high.append(thing(name, detailed.mesh(MATERIALS, TILE, entry["bevel"]), spots[name]))
    if facts["kind"] != "column" and name not in ("urn", "ball", "cupola", "vent") and not facts.get("free"):       # the wall around it, for the shade it gives
        wall, opening = Part(name + " wall"), facts.get("opening")
        hole = []
        if opening:
            w, h, head = opening
            hole = [arch(w, h, 32) if head == "round" else circle(w / 2, 40, 0, .5) if head == "circle" else rect(w, h)]
        bottom = -.0 if facts.get("sill", 1) == 0 else -1.2
        wall.prism([(-2.4, bottom), (2.4, bottom), (2.4, 4.4), (-2.4, 4.4)], 0, .4, "white", hole)
        if bottom == 0 and hole:
            wall.verts, wall.faces = [], []
            w, h, head = opening
            outline = [(-2.4, 0), (-w / 2, 0), *([(x, z) for x, z in arch(w, h, 32)[2:]][::-1] if head == "round" else [(-w / 2, h), (w / 2, h)]), (w / 2, 0), (2.4, 0), (2.4, 4.4), (-2.4, 4.4)]
            wall.prism(outline, 0, .4, "white")
        if opening:                                       # darkness behind, for the gaps between leaves
            deep = facts.get("deep", .2)
            wall.prism([(x * 1.2, z * 1.1 - .1) for x, z in hole[0]], deep + .03, deep + .04, "dark", back=False, sides=False)
        high.append(thing(name + " wall", wall.mesh(MATERIALS, TILE), spots[name]))
    simple = Part(name + " low")
    entry["low"](simple)
    mesh = simple.mesh(SLOT, {})
    mesh.set_sharp_from_angle(angle=math.radians(52))
    tag(mesh, i)
    low.append(thing(name + " low", mesh, spots[name]))
    if entry["card"]:
        flat = Part(name + " card")
        for slot, x0, x1, z0, z1 in side_by_side(entry["card"]):
            flat.box(x0, x1, 0, .1, z0, z1, slot, skip="klrtb")
        mesh = flat.mesh(SLOT, {})
        tag(mesh, i)
        cards.append(thing(name + " card", mesh, spots[name]))
detailed_triangles = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in high if not o.name.endswith("wall"))
high = [join(high, "high")]
low, cards = join(low, "low"), join(cards, "cards")


def unwrap(things):
    """Lay all faces out on one square sheet. The shapes come with flat coordinates in metres,
    so they only need shrinking where detail matters less, and packing."""
    for o in things:
        uv, part = uv_of(o.data), np.empty(len(o.data.polygons), np.int32)
        o.data.attributes["part"].data.foreach_get("value", part)
        share = np.array([PARTS[n]["facts"].get("detail", 1) * (CARD if o.name == "cards" else 1) for n in names], np.float32)
        counts = np.array([p.loop_total for p in o.data.polygons])
        o.data.uv_layers[0].uv.foreach_set("vector", (uv * np.repeat(share[part], counts)[:, None]).ravel())
    select(things)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(margin=6 / 2048, margin_method="FRACTION", rotate=True, scale=True, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")


unwrap([low, cards])


def shares(o):
    """How much of the sheet each part takes, in percent."""
    uv, out = uv_of(o.data), {}
    part = np.empty(len(o.data.polygons), np.int32)
    o.data.attributes["part"].data.foreach_get("value", part)
    for f in o.data.polygons:
        loops = list(f.loop_indices)
        out[names[part[f.index]]] = out.get(names[part[f.index]], 0) + 50 * abs(sum(uv[a][0] * uv[b][1] - uv[b][0] * uv[a][1] for a, b in zip(loops, loops[1:] + loops[:1])))
    return ", ".join(f"{n} {a:.1f}" for n, a in sorted(out.items(), key=lambda x: -x[1]))


def density(o, size):
    p = o.data.polygons
    uv = uv_of(o.data)
    flat = sum(abs(sum(uv[a][0] * uv[b][1] - uv[b][0] * uv[a][1] for a, b in zip(f.loop_indices, [*f.loop_indices[1:], f.loop_indices[0]]))) / 2 for f in p)
    return math.sqrt(flat * size * size / sum(f.area for f in p))


# --- the trims, one strip above the other -----------------------------------------------------------------------
gap, total = .05, 0
for t in TRIMS.values():
    points = t["profile"]
    t["runs"] = [0]
    for a, b in zip(points, points[1:]):
        t["runs"].append(t["runs"][-1] + math.dist(a, b))
    total += t["runs"][-1] + gap
at, strips, details = gap / 2, [], []
for i, (name, t) in enumerate(TRIMS.items()):
    t["v"] = [(at + r) / total for r in t["runs"]]
    at += t["runs"][-1] + gap
    spot = Vector((60, i * 6, 0))
    detailed = Part("trim " + name)
    t["high"](detailed, -1.0, LONG + 1.0)
    details.append(thing(name, detailed.mesh(MATERIALS, TILE, .004), spot))
    if t["wall"]:
        wall = Part(name + " wall")
        wall.box(-1, LONG + 1, .001, .2, -1.5, 2.5, "white")
        details.append(thing(name + " wall", wall.mesh(MATERIALS, TILE), spot))
    points = t["profile"]
    front = .11 if t["see_through"] else 0
    verts = [(x, -o - front, z) for x in (0, LONG) for o, z in points]
    k = len(points)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], [(m, k + m, k + m + 1, m + 1) for m in range(k - 1)])
    layer = mesh.uv_layers.new(name="UVMap")
    for m, face in enumerate(mesh.polygons):
        face.use_smooth = False
        for loop, uv in zip(face.loop_indices, [(0, t["v"][m]), (1, t["v"][m]), (1, t["v"][m + 1]), (0, t["v"][m + 1])]):
            layer.data[loop].uv = uv
    strips.append(thing(name + " strip", mesh, spot))
details, strips = [join(details, "trim details")], join(strips, "strips")

# --- baking ----------------------------------------------------------------------------------------------------------
get_ready([low, cards, strips])


def shapes(o):
    """The simple shapes per part and colour slot, as plain lists."""
    mesh = o.data
    part = np.empty(len(mesh.polygons), np.int32)
    mesh.attributes["part"].data.foreach_get("value", part)
    uv = uv_of(mesh)
    out = {}
    for face in mesh.polygons:
        name = names[part[face.index]]
        slot = mesh.materials[face.material_index].name
        group = out.setdefault(name, {}).setdefault(slot, {"at": [], "normal": [], "uv": [], "index": [], "seen": {}})
        corners = []
        for loop in face.loop_indices:
            p = mesh.vertices[mesh.loops[loop].vertex_index].co - spots[name]
            n = mesh.corner_normals[loop].vector
            key = tuple(round(float(c), 4) + 0.0 for c in (*p, *n, *uv[loop]))
            if key not in group["seen"]:
                group["seen"][key] = len(group["seen"])
                group["at"].append(key[:3])
                group["normal"].append(key[3:6])
                group["uv"].append(key[6:])
            corners.append(group["seen"][key])
        group["index"] += [c for i in range(1, len(corners) - 1) for c in (corners[0], corners[i], corners[i + 1])]
    for groups in out.values():
        for g in groups.values():
            del g["seen"]
    return out


simple, flat = shapes(low), shapes(cards)
print(f"PARTS {len(names)}: {detailed_triangles} triangles in detail, {sum(len(p.vertices) - 2 for p in low.data.polygons)} simple; {density(low, KIT[0]):.0f} px/m, cards {density(cards, KIT[0]):.0f}")
print("SHARES", shares(low))
print("SIMPLE", ", ".join(f"{n} {sum(len(g['index']) // 3 for g in simple[n].values())}" for n in names))

if LOOK:
    show_as("real")
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.rotation_euler = 4, (math.radians(50), 0, math.radians(-35))
    scene.collection.objects.link(sun)
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.6, .7, .8, 1)
    for o in (low, cards, strips):
        o.hide_render = True
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", 54
    camera.rotation_euler = (math.radians(62), 0, 0)
    middle = Vector((22.5, 18, 1.5))
    camera.location = middle + Vector((0, -80 * math.sin(math.radians(62)), 80 * math.cos(math.radians(62))))
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.cycles.samples = 32
    scene.render.resolution_x, scene.render.resolution_y = 2000, 1500
    scene.render.filepath = str(HERE / "look.png")
    bpy.ops.render.render(write_still=True)
    for o in (low, cards, strips):
        o.hide_render = False

save(SHEETS, bake(KIT, [(high, low, .1, .5), (high, cards, 1.7, 3.2)], QUICK))
if SHEETS == "kit":
    save("trim", bake(SHEET, [(details, strips, .08, .5)], QUICK), see_through=True)

kit = {"parts": {n: {**PARTS[n]["facts"], "about": " ".join((PARTS[n].get("about") or "").split()), "low": simple[n], **({"card": flat[n]} if n in flat else {})} for n in names},
       "trims": {n: {k: t[k] for k in ("slot", "profile", "v", "far", "see_through", "wall")} | {"long": LONG, "about": " ".join((t["high"].__doc__ or "").split())} for n, t in TRIMS.items()}}
if (OUT / "kit.json").exists():                                            # keep the parts on the other picture
    old = json.loads((OUT / "kit.json").read_text())
    others = {n: p for n, p in old["parts"].items() if p.get("sheet", "kit") != SHEETS}
    kit = {"parts": {**others, **kit["parts"]} if SHEETS == "grand" else {**kit["parts"], **others}, "trims": old["trims"] if SHEETS == "grand" else kit["trims"]}
(OUT / "kit.json").write_text(json.dumps(kit, separators=(",", ":")))
print(f"DONE in {time.time() - started:.0f} s, kit.json {(OUT / 'kit.json').stat().st_size / 1024:.0f} KiB")

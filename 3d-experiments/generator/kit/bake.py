"""Bake the detailed parts on to the simple ones.

    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 --python bake.py
    ... -- --quick        half size and few samples, to check a new part
    ... -- --look         also writes look.png: the detailed parts, rendered

out:  kit.json                                  the simple shapes, trims and facts, read by the generator
      ../../viewer/library/{kit,trim}_*.webp    base colour, normal, and occlusion/roughness/metal
"""
import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
from parts import PARTS
from shapes import Part, arch, circle, rect
from trims import LONG, TRIMS

READY, OUT = HERE.parent.parent / "library" / "textures" / "ready", HERE.parent.parent / "viewer" / "library"
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
QUICK, LOOK = "--quick" in args, "--look" in args
KIT, SHEET = (1024, 1024) if QUICK else (2048, 2048), (512, 1024) if QUICK else (1024, 2048)
CARD = .4                                 # the far stand-ins get this share of the detail
started = time.time()

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# --- what the detailed parts are made of: a texture, or (colour, roughness, metal) -------------------------
TEXTURED = {"white": "plaster", "paint": "paint", "teak": "teak", "stone": "stone", "tile": "roof-round"}
PLAIN = {"glass": ((.028, .04, .045), .08, 0), "iron": ((.03, .032, .034), .5, .6), "brass": ((.62, .4, .14), .32, 1), "gold": ((.7, .47, .16), .35, .8),
         "dark": ((.02, .018, .016), .9, 0), "enamel": ((.8, .76, .64), .3, 0), "lead": ((.2, .36, .31), .6, .1), "clay": ((.32, .1, .05), .8, 0),
         "glow": ((1, .62, .25), .4, 0), "red cloth": ((.4, .05, .04), .95, 0), "blue cloth": ((.05, .1, .28), .95, 0), "gold cloth": ((.6, .36, .06), .95, 0)}
library = json.loads((READY.parent / "textures.json").read_text())
TILE = {ours: library[theirs]["size"] for ours, theirs in TEXTURED.items()}
MATERIALS, SWITCHES = {}, []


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
    base, rough = new("ShaderNodeEmission"), new("ShaderNodeEmission")
    if name in TEXTURED:
        colour, orm, normal = (picture(tree, READY / f"{TEXTURED[name]}_{kind}.png", kind == "base") for kind in ("base", "orm", "normal"))
        bend = new("ShaderNodeNormalMap")
        bend.inputs["Strength"].default_value = .6
        link(normal.outputs["Color"], bend.inputs["Color"])
        link(bend.outputs["Normal"], shader.inputs["Normal"])
        link(colour.outputs["Color"], shader.inputs["Base Color"])
        link(colour.outputs["Color"], base.inputs["Color"])
        link(orm.outputs["Color"], rough.inputs["Color"])
    else:
        colour, r, metal = PLAIN[name]
        base.inputs["Color"].default_value = (*colour, 1)
        shader.inputs["Base Color"].default_value = (*colour, 1)
        shader.inputs["Roughness"].default_value, shader.inputs["Metallic"].default_value = r, metal
        rough.inputs["Color"].default_value = (1, r, metal, 1)
    white = new("ShaderNodeEmission")
    white.inputs["Color"].default_value = (1, 1, 1, 1)
    SWITCHES.append((tree, {"real": shader.outputs[0], "base": base.outputs[0], "rough": rough.outputs[0], "cover": white.outputs[0]}))
    MATERIALS[name] = m


for name in [*TEXTURED, *PLAIN]:
    make(name)
SLOTS = ("plain", "joinery", "trim", "walls", "roof", "stone")
SLOT = {s: bpy.data.materials.new(s) for s in SLOTS}


def show_as(kind):
    for tree, outputs in SWITCHES:
        tree.links.new(outputs[kind], tree.nodes["Material Output"].inputs["Surface"])


def thing(name, mesh, spot=(0, 0, 0)):
    o = bpy.data.objects.new(name, mesh)
    o.location = spot
    scene.collection.objects.link(o)
    return o


def select(things, active=None):
    bpy.ops.object.select_all(action="DESELECT")
    for t in things:
        t.select_set(True)
    bpy.context.view_layer.objects.active = active or things[0]


def join(things, name):
    select(things)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.join()
    out = bpy.context.view_layer.objects.active
    out.name = name
    return out


def tag(mesh, number):
    mesh.attributes.new("part", "INT", "FACE").data.foreach_set("value", np.full(len(mesh.polygons), number, np.int32))


# --- the parts: detailed, simple and flat, side by side ---------------------------------------------------------
names = list(PARTS)
spots = {n: Vector((i % 6 * 9, i // 6 * 9, 0)) for i, n in enumerate(names)}
high, low, cards = [], [], []
for i, name in enumerate(names):
    entry, facts = PARTS[name], PARTS[name]["facts"]
    detailed = Part(name)
    entry["high"](detailed)
    high.append(thing(name, detailed.mesh(MATERIALS, TILE, entry["bevel"]), spots[name]))
    if facts["kind"] != "column" and name not in ("urn", "ball", "cupola", "vent"):       # the wall around it, for the shade it gives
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
        for slot, x0, x1, z0, z1 in entry["card"]:
            flat.box(x0, x1, 0, .1, z0, z1, slot, skip="klrtb")
        mesh = flat.mesh(SLOT, {})
        tag(mesh, i)
        cards.append(thing(name + " card", mesh, spots[name]))
detailed_triangles = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in high if not o.name.endswith("wall"))
high = [join(high, "high")]
low, cards = join(low, "low"), join(cards, "cards")


def uv_of(mesh):
    uv = np.empty(len(mesh.loops) * 2, np.float32)
    mesh.uv_layers[0].uv.foreach_get("vector", uv)
    return uv.reshape(-1, 2)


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
scene.render.engine = "CYCLES"
preferences = bpy.context.preferences.addons["cycles"].preferences
preferences.compute_device_type = "METAL"
preferences.get_devices()
for device in preferences.devices:
    device.use = device.type == "METAL"
scene.cycles.device = "GPU"
scene.world = bpy.data.worlds.new("plain")
for o in (low, cards, strips):                            # what is baked on to must not cast shade itself
    o.visible_diffuse = o.visible_glossy = o.visible_shadow = o.visible_transmission = False


def bake(size, sources, targets, kinds):
    """targets: [(object, how far out the rays start, how far they go)]. One picture for all of them."""
    out = {}
    for t, _, _ in targets:
        m = bpy.data.materials.new("target")
        m.use_nodes = True
        t.data.materials.clear()
        t.data.materials.append(m)
        t.data.polygons.foreach_set("material_index", np.zeros(len(t.data.polygons), np.int32))
        m.node_tree.nodes.active = m.node_tree.nodes.new("ShaderNodeTexImage")
    for kind, how, samples in kinds:
        image = bpy.data.images.new(kind, *size, float_buffer=True, alpha=True)
        image.colorspace_settings.name = "Non-Color"
        show_as({"base": "base", "rough": "rough", "cover": "cover"}.get(kind, "real"))
        scene.cycles.samples = max(2, samples // 4) if QUICK else samples
        for i, (t, away, reach) in enumerate(targets):
            t.data.materials[0].node_tree.nodes.active.image = image
            select([*sources, t], t)
            bpy.ops.object.bake(type=how, use_selected_to_active=True, cage_extrusion=away, max_ray_distance=reach, margin=0, use_clear=i == 0,
                                normal_space="TANGENT")
        data = np.empty(size[0] * size[1] * 4, np.float32)
        image.pixels.foreach_get(data)
        out[kind] = data.reshape(size[1], size[0], 4)[::-1]
        print(f"BAKED {kind} {time.time() - started:.0f} s", flush=True)
    return out


def srgb(c):
    return np.where(c <= .0031308, c * 12.92, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - .055)


def fill(maps, reach):
    """Spread the edges of what was baked into the empty pixels around it, so that no seam shows."""
    done = maps["cover"][..., 0] > .5
    for _ in range(reach):
        grown = done.copy()
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            new = np.roll(done, step, axis) & ~grown
            for kind in ("base", "rough", "normal", "shade"):
                maps[kind][new] = np.roll(maps[kind], step, axis)[new]
            grown |= new
        done = grown


def save(name, maps, see_through=False):
    fill(maps, 5)
    ao = np.clip(maps["shade"][..., :1], 0, 1)
    base = srgb(np.clip(maps["base"][..., :3], 0, 1)) * (.72 + .28 * ao)            # a little shade in the colour itself, as phones show few shadows
    rough = maps["rough"][..., :3]
    hit = maps["cover"][..., :1]
    if see_through:
        base = np.dstack([base, hit])
    orm = np.dstack([ao, rough[..., 1:2], rough[..., 2:3]])
    maps["normal"][maps["normal"][..., 2] < .55] = .5, .5, 1, 1          # seen from inside a solid, or nothing there
    OUT.mkdir(parents=True, exist_ok=True)
    for kind, data, quality in (("base", base, 86), ("normal", maps["normal"][..., :3], 90), ("orm", orm, 80)):
        h, w = data.shape[:2]
        rgba = np.ones((h, w, 4), np.float32)
        rgba[..., :data.shape[2]] = data
        image = bpy.data.images.new(f"{name} {kind}", w, h, alpha=True, float_buffer=False)
        image.colorspace_settings.name = "Non-Color"
        image.alpha_mode = "CHANNEL_PACKED"
        image.pixels.foreach_set(np.clip(rgba[::-1], 0, 1).ravel().astype(np.float32))
        image.file_format = "WEBP"
        path = OUT / f"{name}_{kind}.webp"
        image.save(filepath=str(path), quality=quality)
        print(f"WROTE {path.name} {path.stat().st_size / 1024:.0f} KiB")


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

KINDS = [("base", "EMIT", 8), ("rough", "EMIT", 4), ("cover", "EMIT", 8), ("normal", "NORMAL", 8), ("shade", "AO", 64)]
save("kit", bake(KIT, high, [(low, .1, .5), (cards, 1.7, 3.2)], KINDS))
save("trim", bake(SHEET, details, [(strips, .08, .5)], KINDS), True)

kit = {"parts": {n: {**PARTS[n]["facts"], "about": " ".join((PARTS[n].get("about") or "").split()), "low": simple[n], **({"card": flat[n]} if n in flat else {})} for n in names},
       "trims": {n: {k: t[k] for k in ("slot", "profile", "v", "far", "see_through")} | {"long": LONG} for n, t in TRIMS.items()}}
(HERE / "kit.json").write_text(json.dumps(kit, separators=(",", ":")))
print(f"DONE in {time.time() - started:.0f} s, kit.json {(HERE / 'kit.json').stat().st_size / 1024:.0f} KiB")

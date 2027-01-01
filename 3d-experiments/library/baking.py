"""Shared by generator/kit/bake.py and library/models/bake.py, inside Blender: takes the detail of heavy
models and writes it into pictures for light ones."""
import time
from pathlib import Path

import bpy
import numpy as np

OUT = Path(__file__).resolve().parent.parent / "viewer" / "library"
KINDS = [("base", "EMIT", 8), ("rough", "EMIT", 4), ("cover", "EMIT", 8), ("normal", "NORMAL", 8), ("shade", "AO", 64)]
SWITCHES = []                             # every detailed material, and what it can show
started = time.time()


def switchable(m, real, base, rough):
    """Let a material show its colour or its roughness by itself. base, rough: a socket, or a plain colour."""
    outputs = {"real": real}
    for kind, source in (("base", base), ("rough", rough), ("cover", (1, 1, 1))):
        glow = m.node_tree.nodes.new("ShaderNodeEmission")
        if isinstance(source, tuple):
            glow.inputs["Color"].default_value = (*source, 1)
        else:
            m.node_tree.links.new(source, glow.inputs["Color"])
        outputs[kind] = glow.outputs[0]
    SWITCHES.append((m.node_tree, outputs))


def show_as(kind):
    for tree, outputs in SWITCHES:
        out = next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL")
        tree.links.new(outputs[kind], out.inputs["Surface"])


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


def uv_of(mesh):
    uv = np.empty(len(mesh.loops) * 2, np.float32)
    mesh.uv_layers[0].uv.foreach_get("vector", uv)
    return uv.reshape(-1, 2)


def get_ready(targets):
    """Cycles on the graphics card. What is baked on to must not cast shade itself."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    preferences = bpy.context.preferences.addons["cycles"].preferences
    preferences.compute_device_type = "METAL"
    preferences.get_devices()
    for device in preferences.devices:
        device.use = device.type == "METAL"
    scene.cycles.device = "GPU"
    scene.world = bpy.data.worlds.new("plain")
    for o in targets:
        o.visible_diffuse = o.visible_glossy = o.visible_shadow = o.visible_transmission = False


def bake(size, pairs, quick=False):
    """pairs: [(detailed objects, light object, how far out the rays start, how far they go)]. One picture for all of them."""
    scene, out = bpy.context.scene, {}
    for _, t, _, _ in pairs:
        m = bpy.data.materials.new("target")
        m.use_nodes = True
        t.data.materials.clear()
        t.data.materials.append(m)
        t.data.polygons.foreach_set("material_index", np.zeros(len(t.data.polygons), np.int32))
        m.node_tree.nodes.active = m.node_tree.nodes.new("ShaderNodeTexImage")
    for kind, how, samples in KINDS:
        image = bpy.data.images.new(kind, *size, float_buffer=True, alpha=True)
        image.colorspace_settings.name = "Non-Color"
        show_as(kind if kind in ("base", "rough", "cover") else "real")
        scene.cycles.samples = max(2, samples // 4) if quick else samples
        for i, (sources, t, away, reach) in enumerate(pairs):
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


def save(name, maps, see_through=False, spread=5, half=()):
    """see_through: whether empty places are holes, for all of the picture or per pixel. half: kinds to save at half size. Normals as AVIF, because WebP blurs them."""
    holes = np.clip(maps["cover"][..., :1] * 1.8, 0, 1)     # a little too full, so that thin bars do not vanish from afar
    fill(maps, spread)
    ao = np.clip(maps["shade"][..., :1], 0, 1)
    base = srgb(np.clip(maps["base"][..., :3], 0, 1)) * (.72 + .28 * ao)            # a little shade in the colour itself, as phones show few shadows
    rough = maps["rough"][..., :3]
    if np.any(see_through):
        base = np.dstack([base, np.where(np.broadcast_to(np.asarray(see_through)[..., None], holes.shape), holes, 1)])
    orm = np.dstack([ao, rough[..., 1:2], rough[..., 2:3]])
    maps["normal"][maps["normal"][..., 2] < .55] = .5, .5, 1, 1          # seen from inside a solid, or nothing there
    OUT.mkdir(parents=True, exist_ok=True)
    for kind, data, form, quality in (("base", base, "WEBP", 86), ("normal", maps["normal"][..., :3], "AVIF", 88), ("orm", orm, "WEBP", 80)):
        if kind in half:
            data = (data[::2, ::2] + data[1::2, ::2] + data[::2, 1::2] + data[1::2, 1::2]) / 4
        h, w = data.shape[:2]
        rgba = np.ones((h, w, 4), np.float32)
        rgba[..., :data.shape[2]] = data
        image = bpy.data.images.new(f"{name} {kind}", w, h, alpha=True, float_buffer=False)
        image.colorspace_settings.name = "Non-Color"
        image.alpha_mode = "CHANNEL_PACKED"
        image.pixels.foreach_set(np.clip(rgba[::-1], 0, 1).ravel().astype(np.float32))
        image.file_format = form
        path = OUT / f"{name}_{kind}.{form.lower()}"
        image.save(filepath=str(path), quality=quality)
        print(f"WROTE {path.name} {path.stat().st_size / 1024:.0f} KiB")

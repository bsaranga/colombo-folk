"""A flag in the wind: simulated as cloth, and kept as a movement that repeats without a seam."""
import math

import bpy
import numpy as np
from bpy_extras import anim_utils
from mathutils import Euler

TAU = 2 * math.pi
ACROSS, DOWN = 32, 16                                         # squares of cloth
LOOP = 96                                                     # frames until it repeats: 4 seconds


def sheet(name, long, tall):
    """A flat flag. It hangs from its top corner at the pole, and flies along x."""
    mesh = bpy.data.meshes.new(name)
    row = ACROSS + 1
    mesh.from_pydata([(long * i / ACROSS, 0, -tall * j / DOWN) for j in range(DOWN + 1) for i in range(row)], [],
                     [(j * row + row + i, j * row + row + i + 1, j * row + i + 1, j * row + i) for j in range(DOWN) for i in range(ACROSS)])
    at = np.array([(i / ACROSS, 1 - j / DOWN) for j in range(DOWN + 1) for i in range(row)], np.float32)
    corner = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", corner)
    mesh.uv_layers.new(name="metres").uv.foreach_set("vector", at[corner].ravel())
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    return mesh


def fly(long, tall, wind=2000.0, eddy=300.0, sway=4.0, weight=.12, stiff=15.0, rounds=9):
    """Simulates it with Blender's cloth, in a steady wind with eddies that leave the pole on both sides in turn and run along the flag.
    All of that repeats with every loop, so the cloth comes to do nearly the same each time.
    wind and eddy: how strong they are. sway: how far the wind turns, in degrees. stiff: 10 is like denim. Returns every frame after the first three rounds."""
    scene, last = bpy.context.scene, LOOP * rounds
    o = bpy.data.objects.new("Cloth", sheet("Cloth", long, tall))
    scene.collection.objects.link(o)
    o.vertex_groups.new(name="pole").add([j * (ACROSS + 1) for j in range(DOWN + 1)], 1, "REPLACE")
    cloth = o.modifiers.new("Cloth", "CLOTH")
    s = cloth.settings
    s.quality, s.mass, s.air_damping, s.vertex_group_mass = 12, weight, 1.0, "pole"
    s.tension_stiffness = s.compression_stiffness = 40
    s.shear_stiffness, s.bending_stiffness, s.bending_damping = 20, stiff, 1.0
    s.tension_damping = s.compression_damping = s.shear_damping = 8
    cloth.collision_settings.use_collision = cloth.collision_settings.use_self_collision = False
    cloth.point_cache.frame_start, cloth.point_cache.frame_end = 1, last
    scene.frame_start, scene.frame_end, scene.render.fps = 1, last, 24

    def blower(kind):
        bpy.ops.object.effector_add(type=kind)
        return bpy.context.object
    steady, eddies, every, speed = blower("WIND"), [blower("FORCE") for _ in range(4)], 12, 1.9 / 24       # frames between two eddies, and metres a frame
    steady.field.flow = 0
    for e in eddies:
        e.field.falloff_power, e.field.use_min_distance, e.field.distance_min, e.field.flow = 2, True, .45, 0
    for f in range(1, last + 1):
        t = TAU * (f - 1) / LOOP
        steady.field.strength = wind * (1 + .2 * math.sin(t + .4) + .1 * math.sin(3 * t + 1.9))
        steady.rotation_euler = Euler((0, math.pi / 2 - math.radians(3) * math.sin(t + 1), math.radians(sway) * (math.sin(t) + .6 * math.sin(2 * t + 2.2))))       # blows along its own z
        steady.field.keyframe_insert("strength", frame=f)
        steady.keyframe_insert("rotation_euler", frame=f)
        for k, e in enumerate(eddies):
            count, gone = divmod(f - 1 + k * every, every * len(eddies))
            n = (count * len(eddies) - k) % (LOOP // every)                      # which of the eddies of this loop it is
            e.location = (-.1 + gone * speed, .5 * (-1) ** k, -tall * (.5 + .3 * math.sin(n * 2.4)))
            e.field.strength = eddy * (1 + .45 * math.sin(n * 1.7 + 1))
            e.keyframe_insert("location", frame=f)
            e.field.keyframe_insert("strength", frame=f)
    out, graph = [], bpy.context.evaluated_depsgraph_get()
    for f in range(1, last + 1):
        scene.frame_set(f)
        at = np.empty(len(o.data.vertices) * 3, np.float32)
        o.evaluated_get(graph).data.vertices.foreach_get("co", at)
        out.append(at.reshape(-1, 3))
    for x in (o, steady, *eddies):
        bpy.data.objects.remove(x)
    return np.array(out[LOOP * 3 - 24:])


def loop(frames, blend=24):
    """Cuts out the stretch whose two ends are most alike, and lets its end pass over into what came before its beginning.
    Returns LOOP frames, and how far apart the two ends were on average, in metres."""
    apart = np.sqrt(((frames[:-LOOP] - frames[LOOP:]) ** 2).sum(2).mean(1))      # each frame against the same moment one round later
    window = np.convolve(apart, np.ones(blend) / blend, "valid")
    first = int(window.argmin()) + blend                      # the blend ends where the loop starts again
    out = frames[first:first + LOOP].copy()
    t = np.arange(1, blend + 1) / (blend + 1)
    t = (t * t * (3 - 2 * t))[:, None, None]
    out[-blend:] = out[-blend:] * (1 - t) + frames[first - blend:first] * t
    return out, float(window.min())


def save(file, frames):
    np.savez_compressed(file, tenths=np.round(frames * 10000).astype(np.int16))  # tenths of a millimetre


def hang(name, file, long, tall, collection, material):
    """The flag, with one shape for each frame and a curve on the timeline that runs through them without end. Flat if there is no file."""
    o = bpy.data.objects.new(name, sheet(name, long, tall))
    collection.objects.link(o)
    o.data.materials.append(material)
    if not file.exists():
        return o
    frames = np.load(file)["tenths"].astype(np.float32) / 10000
    o.data.vertices.foreach_set("co", frames[0].ravel())
    for i in range(LOOP + 1):                                 # the last is the first again
        o.shape_key_add(name=f"Frame {i + 1}", from_mix=False).data.foreach_set("co", frames[i % LOOP].ravel())
    keys = o.data.shape_keys
    keys.name, keys.use_relative = name, False
    for f, i in ((1, 0), (LOOP + 1, LOOP)):
        keys.eval_time = keys.key_blocks[i].frame
        keys.keyframe_insert("eval_time", frame=f)
    run = anim_utils.action_get_channelbag_for_slot(keys.animation_data.action, keys.animation_data.action_slot).fcurves[0]
    for k in run.keyframe_points:
        k.interpolation = "LINEAR"
    run.modifiers.new("CYCLES")
    return o

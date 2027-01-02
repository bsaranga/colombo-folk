"""The Harbour Office, modelled from its design sheet.

Inside Blender:  import harbour_office; harbour_office.build()
Without a window:  Blender -b --factory-startup --python harbour_office.py -- out.blend
Let it rain again: Blender -b --factory-startup --python harbour_office.py -- rain

x to the right, y into the picture, z up, in metres. The front looks towards -y and the quay is at 0.
Storeys and roofs follow the sheet's perspective; plan, bays and sizes its elevations: 28 m wide, 11.8 m to the top
of the parapet, 16 m deep with the porch and the steps. Every stage replaces what it made before."""
import importlib
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import flags  # noqa: E402
import ropes  # noqa: E402
import shaping  # noqa: E402
import weathering  # noqa: E402

importlib.reload(flags)
importlib.reload(ropes)
importlib.reload(shaping)
importlib.reload(weathering)
from shaping import TAU, TILE, Frame, Part, arc_band, around, gable, glazed, lathe, ridge, shutters, sweep, tiles, tube, voussoirs, wall  # noqa: E402

PICTURES = HERE.parent / "library" / "textures" / "ready"
WEATHER = HERE / "weather"                                    # what the rain left behind
FLAG = (HERE / "flag.npz", 3.2, 2.05)                         # its movement, and its size
STRENGTH = [(5, 1.5, 10, .5)] * 2 + [(1.5, 1.1, 5, .9), (1, .6, 5, .8)]         # for each group: how strongly dirt, damp and rust show, and small amounts

# --- sizes --------------------------------------------------------------------------------------
X, DEEP, CORNER = 14.0, 12.0, .8                          # half the width of the main block, its depth, and its corner piers
T, FRONT, BACK = 3.0, -1.0, 4.8                           # the tower: half its width, its front and its back
P, PORCH = 2.5, -3.2                                      # the porch: half its width, and its front
BAY, SIDE, REAR, HALF = 2.55, 2.6, 2.64, .925             # from arch to arch on the front, the sides and the back; half an arch
FLOOR, SPRING, STRING, UPPER, SPRING2, ARCHITRAVE, CORNICE, TOP, PARAPET = .45, 3.05, 4.55, 4.9, 8.0, 9.3, 9.85, 10.4, 11.8
EAVES, RIDGE = (.6, 10.72), (6.0, 13.0)                   # y and z of the roof
BALCONY, TOWER = 6.4, 13.35
QUAY = (-17.2, 17.2, -6.6, 14.6)
PALM, PALM_SIZE = (-4.9, -2.9, 0), .9
CRATES = [(-15.6, 1.5, 1.9, 1.35, 1.3, 84), (-15.75, 3.9, 1.7, 1.4, 1.25, 96), (6.5, -1.5, 1.45, 1.15, 1.2, 8), (10.6, -1.45, 1.4, 1.2, 1.25, -6), (8.9, -1.3, .9, .8, .75, 20)]     # x, y, width, depth, height, turn
ANCHOR = Matrix.Translation((-13.1, -4.3, .1)) @ Matrix.Rotation(math.radians(12), 4, "Z") @ Matrix.Rotation(math.radians(-9), 4, "X")
BOLLARD, MOORING = (5.0, -5.75, 0), (-7.2, -5.95, 0)

STRING_PROFILE = [(0, 0), (.06, .02), (.06, .1), (.12, .14), (.2, .2), (.2, .29), (.23, .3), (.23, .35), (0, .37)]
CORNICE_PROFILE = [(0, 0), (.08, 0), (.08, .12), (.15, .16), (.24, .19), (.34, .28), (.34, .33), (.5, .35), (.5, .46), (.56, .49), (.56, .55), (0, .58)]
IMPOST = [(0, 0), (.035, .01), (.035, .06), (.08, .11), (.08, .16), (.13, .19), (.13, .28), (0, .3)]
BASE = [(.11, 0), (.11, .3), (.07, .35), (.03, .38), (0, .41)]
FILLET = [(0, 0), (.05, .01), (.05, .12), (0, .13)]
BALUSTER = [(0, 0), (.098, 0), (.098, .09), (.058, .115), (.052, .15), (.088, .25), (.098, .34), (.083, .47), (.052, .66), (.043, .77), (.062, .82), (.062, .86), (.094, .9), (.094, 1), (0, 1)]
KNOB = [(0, 0), (.2, 0), (.2, .05), (.12, .09), (.17, .16), (.18, .24), (.13, .32), (.05, .37), (0, .4)]
URN = [(0, 0), (.24, 0), (.24, .06), (.12, .12), (.1, .2), (.24, .34), (.29, .48), (.27, .56), (.31, .6), (.31, .64), (.2, .68), (.11, .78), (.13, .84), (.07, .95), (0, 1.02)]


# --- materials ----------------------------------------------------------------------------------
def linear(colour):
    """From what a screen shows, 0 to 255 or #rrggbb, to light."""
    if isinstance(colour, str):
        colour = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
    return [(c / 255 / 12.92) if c / 255 < .04045 else ((c / 255 + .055) / 1.055) ** 2.4 for c in colour]


def material(name, picture=None, size=2.0, colour="#ffffff", times=1.0, rough=None, metal=0.0, relief=1.0, grime=.55, soil="#4a3826", worn=None, shine=.5, shaded=True):
    """A picture from the library, tinted, darker where dirt gathers. Without a picture: plain.
    worn: what the rain does to it, as the colours of dirt and moss, and how much of the moss. shaded: whether its faces carry shades of their own."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    tree = m.node_tree
    tree.nodes.clear()
    node = lambda kind, **set_: [n := tree.nodes.new("ShaderNode" + kind), [setattr(n, k, v) for k, v in set_.items()]][0]
    link = lambda a, b: tree.links.new(a, b)
    times_ = lambda a, b: [n := node("VectorMath", operation="MULTIPLY"), link(a, n.inputs[0]), link(b, n.inputs[1]) if hasattr(b, "links") else setattr(n.inputs[1], "default_value", b)][0].outputs[0]
    shader, out = node("BsdfPrincipled"), node("OutputMaterial")
    link(shader.outputs[0], out.inputs[0])
    tint = [c * times for c in linear(colour)]
    dull = rough
    if picture:
        place, scale = node("UVMap", uv_map="metres"), node("Mapping")
        scale.inputs["Scale"].default_value = (1 / size, 1 / size, 1)
        link(place.outputs[0], scale.inputs[0])

        def image(kind, colours):
            n = node("TexImage", image=bpy.data.images.load(str(PICTURES / f"{picture}_{kind}.png"), check_existing=True))
            n.image.colorspace_settings.name = colours
            link(scale.outputs[0], n.inputs[0])
            return n.outputs[0]
        lit = times_(image("base", "sRGB"), tint)
        normal = node("NormalMap", uv_map="metres")
        normal.inputs["Strength"].default_value = relief
        link(image("normal", "Non-Color"), normal.inputs["Color"])
        link(normal.outputs[0], shader.inputs["Normal"])
        if rough is None:
            split = node("SeparateColor")
            link(image("orm", "Non-Color"), split.inputs[0])
            dull = split.outputs[1]
    else:
        plain = node("RGB")
        plain.outputs[0].default_value = (*tint, 1)
        lit = plain.outputs[0]
    if shaded:
        lit = times_(lit, node("VertexColor", layer_name="shade").outputs[0])
    if grime:
        hollow, where, mix = node("AmbientOcclusion", samples=8), node("MapRange"), node("MixRGB", blend_type="MIX")
        hollow.inputs["Distance"].default_value = .45
        for k, v in zip(("From Min", "From Max", "To Min", "To Max"), (.25, .95, grime, 0)):
            where.inputs[k].default_value = v
        link(hollow.outputs["AO"], where.inputs["Value"])
        link(where.outputs[0], mix.inputs[0])
        link(lit, mix.inputs[1])
        mix.inputs[2].default_value = (*linear(soil), 1)
        lit = mix.outputs[0]
    if worn and "Weathering" in bpy.data.node_groups:
        rain_ = node("Group", node_tree=bpy.data.node_groups["Weathering"])
        link(lit, rain_.inputs["Color"])
        for k, v in zip(("Dirt", "Moss"), worn):
            rain_.inputs[k].default_value = (*linear(v), 1)
        rain_.inputs["Mossy"].default_value = worn[2]
        if rough is None:
            link(dull, rain_.inputs["Roughness"])
        else:
            rain_.inputs["Roughness"].default_value = rough
        lit, dull = rain_.outputs
    link(lit, shader.inputs["Base Color"])
    if hasattr(dull, "links"):
        link(dull, shader.inputs["Roughness"])
    else:
        shader.inputs["Roughness"].default_value = dull
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Specular IOR Level"].default_value = shine
    return m


def materials():
    if (WEATHER / "weather.1001.webp").exists():
        weathering.overlay(WEATHER, len(GROUPS))
    return {
        "stone": material("stone", "ashlar", 2.4, "#ecd0a6", 1.2, grime=.7, soil="#3d2714", worn=("#6b5c4a", "#4c5230", .75)),
        "trim": material("trim", "plaster-worn", 2.4, "#f3dcb8", 1.24, grime=.7, soil="#4a301a", worn=("#62564a", "#4a5032", .75)),
        "paving": material("paving", "stone-fine", 1.9, "#dfcbb4", 1.22, grime=.85, soil="#1c130b", worn=("#5a4d3f", "#454c2b", .55)),
        "inside": material("inside", "plaster", 2.0, "#a58a66"),
        "floor": material("floor", "floor-tile", 2.0, "#a8a08c", .75),
        "tile": material("tile", "plaster-worn", 1.1, "#ab5433", 1.05, grime=.75, soil="#2e140b", worn=("#5b4a40", "#5d6140", .8)),
        "gap": material("gap", None, colour="#2b130b", rough=1, grime=0),
        "green": material("green", "paint", 1.2, "#4b6459", rough=.75, grime=.5, soil="#10201a", worn=("#8a8472", "#4a5138", .3)),
        "wood": material("wood", "teak", .8, "#e2dcd4", 1.3, grime=.5, soil="#170d07", worn=("#6a5a4a", "#3f4428", .3)),
        "crate": material("crate", "teak", .9, "#d9dcc4", 3.3, grime=.6, soil="#1d1109", worn=("#6a5a4a", "#4a5030", .35)),
        "glass": material("glass", None, colour="#1c2b30", rough=.12, grime=0),
        "dark": material("dark", None, colour="#050606", rough=1, grime=0, shine=0),
        "iron": material("iron", None, colour="#3f3a37", rough=.5, metal=.55, grime=.5, soil="#3a2012", worn=("#7a4a2c", "#6b3d20", .5)),
        "rope": material("rope", None, colour="#b08c58", rough=.95, grime=.7),
        "line": material("line", None, colour="#b08c58", rough=.95, grime=.8, soil="#33200f", shaded=False),
        "leaves": material("leaves", None, colour="#54772a", rough=.5, grime=.45, soil="#14240a"),
        "bark": material("bark", None, colour="#6e5638", rough=.95),
        "soil": material("soil", None, colour="#2b1d12", rough=1, grime=0),
        "water": material("water", None, colour="#3aa0ff", rough=.2, grime=0),
        "flag": flag_material(),
    }


def flag_material():
    """Red, white and red, with an anchor: the sheet's own badge is too small to read."""
    high, wide = 256, 400
    y, x = np.mgrid[:high, :wide]
    u, v = (x - wide / 2) / 78, (y - high / 2) / 78
    red = np.abs(v) > .56
    ring = np.abs(np.hypot(u, v - .36) - .09) < .035
    shank = (np.abs(u) < .035) & (np.abs(v + .02) < .32)
    stock = (np.abs(u) < .17) & (np.abs(v - .2) < .03)
    arms = (np.abs(np.hypot(u, v + .02) - .33) < .04) & (v < -.1)
    flukes = (np.abs(np.abs(u) - .30) + np.abs(v + .12) * .8) < .09
    ink = red | ring | shank | stock | arms | flukes
    rgba = np.ones((high, wide, 4), np.float32)
    rgba[..., :3] = np.where(ink[..., None], (.72, .10, .08), (.93, .90, .84))
    picture = bpy.data.images.get("harbour-flag") or bpy.data.images.new("harbour-flag", wide, high)
    picture.pixels.foreach_set(rgba.ravel())
    picture.pack()
    m = material("flag", None, rough=.8, grime=0)
    tree = m.node_tree
    n = tree.nodes.new("ShaderNodeTexImage")
    n.image = picture
    tree.links.new(n.outputs[0], next(x for x in tree.nodes if x.type == "BSDF_PRINCIPLED").inputs["Base Color"])
    return m


# --- stages -------------------------------------------------------------------------------------
STAGES = []


def stage(build):
    STAGES.append(build)
    return build


def place(name):
    """An empty collection of this name."""
    c = bpy.data.collections.get(name)
    if c:
        for o in list(c.objects):
            mesh = o.data
            bpy.data.objects.remove(o)
            if isinstance(mesh, bpy.types.Mesh) and not mesh.users:
                bpy.data.meshes.remove(mesh)
    else:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    return c


def wings():
    """The two halves of the front, as the middles of their arches."""
    return [[s * (X - CORNER - BAY * (i + .5)) for i in range(4)] for s in (-1, 1)]


LEFT, RIGHT, FACE, BEHIND = Frame(-X, DEEP, -90), Frame(X, 0, 90), Frame(0, 0), Frame(X, DEEP, 180)
SIDES = [CORNER + SIDE * (i + .5) for i in range(4)]
WINDOWS = [CORNER + REAR * (i + .5) + aside for i, aside in ((1, -.05), (2, -.1), (3, -.15), (6, .15), (7, .1), (8, .05))]  # clear of the middle part
ENDS = [CORNER + REAR * (i + .5) for i in (0, 9)]
OUTLINE = [(-X, 0), (X, 0), (X, DEEP), (3, DEEP), (3, DEEP + .5), (-3, DEEP + .5), (-3, DEEP), (-X, DEEP)]


@stage
def walls(m):
    """Two storeys of arches round three sides, windows at the back, and the rooms behind the verandahs."""
    dice, c = random.Random(1), place("1 Walls")
    stone, trim, rooms = Part("Walls"), Part("Arches and mouldings"), Part("Rooms")
    for z0, z1, low, spring in ((0, UPPER, 0, SPRING), (UPPER, TOP, UPPER, SPRING2)):
        faces = [(FACE, -X + CORNER, -T, wings()[0]), (FACE, T, X - CORNER, wings()[1]), (LEFT, CORNER, DEEP - CORNER, SIDES), (RIGHT, CORNER, DEEP - CORNER, SIDES)]
        for at, a, b, arches in faces:
            wall(stone, at, a, b, z0, z1, .7, [(u, HALF, low, spring) for u in arches])
            for u in arches:
                voussoirs(trim, at, u, spring, HALF, dice=dice)
            arches = sorted(arches)
            for u, v in zip(arches[:-1], arches[1:]):         # piers
                around(trim, at, u + HALF, v - HALF, 0, .7, spring - .3, IMPOST)
                if not low:
                    around(trim, at, u + HALF, v - HALF, 0, .7, 0, BASE)
        sill = low + (1.2 if not low else 1.05)
        wall(stone, BEHIND, CORNER, 2 * X - CORNER, z0, z1, .5, [*((u, .8, sill, spring + .1) for u in WINDOWS), *((u, HALF, low, spring) for u in ENDS)])
        for u in WINDOWS:
            voussoirs(trim, BEHIND, u, spring + .1, .8, .22, dice=dice)
            trim.box(u - .98, u + .98, -.12, .2, sill - .16, sill, "trim", at=BEHIND)
        for u in ENDS:
            voussoirs(trim, BEHIND, u, spring, HALF, dice=dice)
        for sx in (-1, 1):                                    # corner piers, and the half piers next to them and to the tower
            x = sorted((sx * X, sx * (X - CORNER)))
            for y in ((0, CORNER), (DEEP - CORNER, DEEP)):
                stone.box(*x, *y, z0, z1, "stone", skip="b" if not low else "bt")
            wide = sorted((sx * X, sx * (X - CORNER - BAY / 2 + HALF)))
            for z, profile in [(spring - .3, IMPOST), *([(0, BASE)] if not low else [])]:
                around(trim, FACE, *wide, 0, CORNER + SIDE / 2 - HALF, z, profile)
                around(trim, FACE, *wide, DEEP - CORNER - SIDE / 2 + HALF, DEEP, z, profile)
                around(trim, FACE, *sorted((sx * T, sx * (T + BAY / 2 - HALF))), 0, .7, z, profile)
    middle = Frame(3, DEEP + .5, 180)                         # the middle of the back stands forward
    wall(stone, middle, 0, 6, 0, UPPER, .5, [(3, 1.1, FLOOR, 2.9)])
    wall(stone, middle, 0, 6, UPPER, TOP, .5, [(3, 1.0, UPPER + 1.05, SPRING2)])
    voussoirs(trim, middle, 3, 2.9, 1.1, dice=dice)
    voussoirs(trim, middle, 3, SPRING2, 1.0, dice=dice)
    for u in (.36, 5.64):
        trim.box(u - .36, u + .36, -.1, .01, .41, ARCHITRAVE, "stone", at=middle)
        around(trim, middle, u - .36, u + .36, -.1, .3, 0, BASE)
    trim.box(1.85, 4.15, -.5, .3, 0, FLOOR / 2, "paving", at=middle)
    trim.box(1.7, 4.3, -.85, .3, 0, FLOOR / 4, "paving", at=middle)
    for z, profile in ((STRING, STRING_PROFILE), (ARCHITRAVE, FILLET), (CORNICE, CORNICE_PROFILE)):
        sweep(trim, OUTLINE, profile, closed=True, z=z)

    inner = 10.9                                              # the rooms: half their width
    for z0, z1, low, spring in ((FLOOR, STRING, FLOOR, 2.75), (UPPER, CORNICE, UPPER, 7.55)):
        for at, a, b, doors in ((Frame(0, 2.7), -inner, -T, wings()[0][1:]), (Frame(0, 2.7), T, inner, wings()[1][1:]),
                                (Frame(-inner, DEEP, -90), .4, DEEP - 2.7, [DEEP - y for y in SIDES[1:]]), (Frame(inner, 0, 90), 2.7, DEEP - .4, SIDES[1:])):
            wall(rooms, at, a, b, z0, z1, .3, [(u, .72, low, spring) for u in doors], "inside")
    rooms.box(-13.65, 13.65, .35, 11.6, 0, FLOOR, "floor", skip="b")
    rooms.box(-13.5, 13.5, .3, 11.6, STRING, UPPER, "floor", skip="b")
    rooms.box(-13.5, 13.5, .5, 11.6, STRING - .06, STRING, "inside", skip="t")
    rooms.box(-13.5, 13.5, .5, 11.6, CORNICE - .05, TOP, "inside")
    return [stone.make(c, m), trim.make(c, m, .012), rooms.make(c, m)]


@stage
def joinery(m):
    """Glass doors behind the verandahs, louvred shutters at the back, the front door and the tower window."""
    dice, c, out = random.Random(13), place("2 Doors and windows"), Part("Doors and windows")
    for low, spring in ((FLOOR, 2.75), (UPPER, 7.55)):
        for at, doors in ((Frame(0, 2.7), wings()[0][1:] + wings()[1][1:]), (Frame(-10.9, DEEP, -90), [DEEP - y for y in SIDES[1:]]), (Frame(10.9, 0, 90), SIDES[1:])):
            for u in doors:
                glazed(out, at, u, low, spring, .72, .12)
    for low, spring in ((1.2, SPRING + .1), (UPPER + 1.05, SPRING2 + .1)):
        for u in WINDOWS:
            shutters(out, BEHIND, u, low, spring, .8, .16, dice)
    middle = Frame(3, DEEP + .5, 180)
    glazed(out, middle, 3, FLOOR, 2.9, 1.1, .2, "wood", 1.1, 2)
    shutters(out, middle, 3, UPPER + 1.05, SPRING2, 1.0, .18, dice)
    glazed(out, Frame(0, FRONT), 0, FLOOR, 3.5, 1.2, .28, "wood", 1.2, 2)
    glazed(out, Frame(0, FRONT), 0, BALCONY + .35, 9.2, .95, .2, "green", .55, 3)
    return [out.make(c, m, weld=False)]


def rail(stone, at, u0, u1, z0, z1, v, count, scale=1.0, caps=True):
    """A balustrade between two points: two rails with turned balusters."""
    low, high = (.12, .17) if caps else (.2, .25)
    wide = .17 if caps else .25
    stone.box(u0, u1, v - wide, v + wide, z0, z0 + low, "trim", at=at, skip="lr")
    stone.box(u0, u1, v - wide + .03, v + wide - .03, z1 - high, z1 - high + .05, "trim", at=at, skip="lr")
    stone.box(u0, u1, v - wide - .03, v + wide + .03, z1 - high + .05, z1, "trim", at=at, skip="lr")
    one, tall = Part("baluster"), z1 - high - z0 - low
    lathe(one, [(r * scale, z * tall) for r, z in BALUSTER], 10)
    for i in range(count):
        stone.stamp(one, at.matrix(u0 + (u1 - u0) * (i + .5) / count, v, z0 + low), DICE.uniform(.93, 1.04))


def die(stone, at, u0, u1, v0, v1, z0, z1, knob=KNOB, size=1.0):
    """A pedestal in a balustrade, with a cap and a knob."""
    stone.box(u0, u1, v0, v1, z0, z1 - .14, "trim", at=at, skip="b")
    stone.box(u0 - .05, u1 + .05, v0 - .05, v1 + .05, z1 - .14, z1, "trim", at=at)
    stone.box(u0 - .03, u1 + .03, v0 - .03, v1 + .03, z0, z0 + .2, "trim", at=at, skip="b")
    if knob:
        lathe(stone, [(r * size, z * size) for r, z in knob], 12, at=at.matrix((u0 + u1) / 2, (v0 + v1) / 2, z1 - .01))


def oval(out, at, u, z, wide, high, v=0.0):
    """A small round window in a stone ring, with two iron bars."""
    ring = [(math.cos(t), math.sin(t)) for t in np.linspace(0, TAU, 25)]
    for (a, b), (c, d) in zip(ring[:-1], ring[1:]):
        for (r0, v0), (r1, v1) in (((1, .0), (1, -.1)), ((1, -.1), (1.32, -.1)), ((1.32, -.1), (1.32, .01))):
            p = lambda x, y, r, v_: at(u + x * (wide + (r - 1) * high), v + v_, z + y * (high + (r - 1) * high))
            out.face([p(a, b, r0, v0), p(c, d, r0, v0), p(c, d, r1, v1), p(a, b, r1, v1)], "trim", smooth=True)
        out.face([at(u, v - .012, z), at(u + c * wide, v - .012, z + d * high), at(u + a * wide, v - .012, z + b * high)], "glass")
    for a, b in (((u, z - high), (u, z + high)), ((u - wide, z), (u + wide, z))):
        tube(out, [at(a[0], v - .03, a[1]), at(b[0], v - .03, b[1])], .02, 4, "iron", smooth=False)


@stage
def rails(m):
    """Balustrades in the upper arches and along the roof, pedestals, and the pointed ends of the building."""
    c, out = place("3 Balustrades and gables"), Part("Balustrades")
    for at, arches in ((FACE, wings()[0] + wings()[1]), (LEFT, SIDES), (RIGHT, SIDES), (BEHIND, ENDS)):
        for u in arches:
            rail(out, at, u - HALF, u + HALF, UPPER + .03, 5.95, .3, 5)
    for s in (-1, 1):                                         # front
        posts = [s * (X - CORNER - BAY * i) for i in range(5)]
        for i, (a, b) in enumerate(zip(posts[:-1], posts[1:])):
            a, b = sorted((a, b))
            rail(out, FACE, a, b, TOP, PARAPET, .32, 6, 1.1, False)
            if i:
                die(out, FACE, posts[i] - .25, posts[i] + .25, .02, .62, TOP, PARAPET + .06)
    for a, n in ((CORNER, 1), (17, -1)):                      # back
        posts = [CORNER + REAR * i for i in range(4)] + [11] if n > 0 else [17] + [CORNER + REAR * i for i in range(7, 11)]
        for i, (a, b) in enumerate(zip(posts[:-1], posts[1:])):
            rail(out, BEHIND, a, b, TOP, PARAPET, .32, 6, 1.1, False)
            if i or n < 0:
                die(out, BEHIND, a - .25, a + .25, .02, .62, TOP, PARAPET + .06)
            if n > 0 and i == 3:
                die(out, BEHIND, b - .25, b + .25, .02, .62, TOP, PARAPET + .06)
    gables = Part("Gables")
    for at in (LEFT, RIGHT):
        for u in (0, DEEP - CORNER):
            die(out, at, u, u + CORNER, 0, CORNER, TOP, PARAPET + .12, KNOB, 1.35)
        gable(gables, at, DEEP / 2, 5.25, TOP, 11.0, 13.2, .5)
        oval(gables, at, DEEP / 2, 11.62, .36, .5)
        for s in (-1, 1):
            u = DEEP / 2 + s * 1.3
            gables.box(u - .1, u + .1, -.07, .01, TOP + .28, 12.2, "trim", at=at)
        die(out, at, DEEP / 2 - .38, DEEP / 2 + .38, -.14, .62, 13.2, 13.95, URN, .95)
    middle = Frame(3, DEEP + .5, 180)
    gable(gables, middle, 3, 3.0, TOP, 10.8, 12.3, .5)
    oval(gables, middle, 3, 11.2, .28, .36)
    die(out, middle, 2.68, 3.32, -.14, .6, 12.3, 12.8, KNOB, 1.3)
    return [out.make(c, m), gables.make(c, m)]


@stage
def roofs(m):
    """Round tiles, one by one, on two long slopes and a short roof across them at the back."""
    dice, c, out = random.Random(4), place("4 Roof"), Part("Tiles")
    (ye, ze), (yr, zr) = EAVES, RIDGE
    rise, half, end = (zr - ze) / (yr - ye), 2.95, 13.5
    cross_low, cross_top = 10.85, 12.25
    main = lambda y: ze + rise * min(y - ye, DEEP - ye - y)
    cross = lambda x: cross_top - (cross_top - cross_low) / half * abs(x)
    long = math.hypot(yr - ye, zr - ze)
    flat = math.cos(math.atan(rise))
    tiles(out, (-end, ye, ze), (1, 0, 0), (0, 1, rise), 2 * end, long, dice, skip=lambda x, y: abs(x - end) < T - .1 and ye + y * flat < BACK - .2)
    tiles(out, (end, DEEP - ye, ze), (-1, 0, 0), (0, -1, rise), 2 * end, long, dice, skip=lambda x, y: abs(x - end) < half and cross(x - end) > ze + y * flat * rise + .25)
    far = DEEP - ye - (cross_top - ze) / rise - .3
    slope = (cross_top - cross_low) / half
    up, run = math.hypot(half, cross_top - cross_low), math.cos(math.atan(slope))
    for s in (1, -1):
        y0 = far if s > 0 else DEEP + .1
        skip = lambda x, y, s=s, y0=y0: main(y0 + s * x) > cross_low + y * run * slope + .22
        tiles(out, (s * half, y0, cross_low), (0, s, 0), (-s, 0, slope), DEEP + .1 - far, up, dice, skip=skip)
    ridge(out, (-end, yr, zr + .07), (end, yr, zr + .07), dice, .19)
    ridge(out, (0, DEEP + .05, cross_top + .07), (0, far + .2, cross_top + .07), dice, .18)
    under = Part("Under the tiles")
    for y0, y1 in ((ye - .3, yr), (DEEP - ye + .3, yr)):
        under.face([(-end, y0, ze - .2), (end, y0, ze - .2), (end, y1, zr - .06), (-end, y1, zr - .06)], "gap")
    for s in (-1, 1):
        under.face([(s * half, far, cross_low - .06), (s * half, DEEP + .1, cross_low - .06), (0, DEEP + .1, cross_top - .06), (0, far, cross_top - .06)], "gap")
    return [out.make(c, m, weld=False), under.make(c, m)]


@stage
def tower(m):
    """The entrance tower with its window, pediment, tiled dome and flag."""
    dice, c = random.Random(5), place("5 Tower")
    stone, trim, dome = Part("Tower"), Part("Tower mouldings"), Part("Dome")
    at = Frame(0, FRONT)
    wall(stone, at, -T, T, 0, BALCONY, .5, [(0, 1.2, FLOOR, 3.5)])
    wall(stone, at, -T, T, BALCONY, 11.0, .5, [(0, .95, BALCONY + .35, 9.2)])
    wall(stone, at, -T, T, 11.0, TOWER, .5, [])
    wall(stone, Frame(-T, BACK, -90), 0, BACK - FRONT, 0, TOWER, .4, [])
    wall(stone, Frame(T, FRONT, 90), 0, BACK - FRONT, 0, TOWER, .4, [])
    wall(stone, Frame(T, BACK, 180), 0, 2 * T, TOP, TOWER, .4, [])
    for sx in (-1, 1):
        for y0, y1, low in ((FRONT - .1, FRONT + .8, 0), (BACK - .8, BACK + .1, TOP + .5)):
            x = sorted((sx * (T + .1), sx * (T - .8)))
            stone.box(*x, y0, y1, low, TOWER, "stone", skip="t")
            if not low:
                around(trim, FACE, *x, y0, y1, 0, BASE)
            around(trim, FACE, *x, y0, y1, TOWER - .55, FILLET)
    block = [(-T - .1, FRONT - .1), (T + .1, FRONT - .1), (T + .1, BACK + .1), (-T - .1, BACK + .1)]
    sweep(trim, [(-T - .1, 0), *block[:2], (T + .1, 0)], STRING_PROFILE, z=BALCONY - .35)
    for z, profile in ((10.95, FILLET), (TOWER, CORNICE_PROFILE)):
        sweep(trim, block, profile, closed=True, z=z)
    trim.box(-T - .1, T + .1, FRONT - .1, BACK + .1, TOWER + .3, TOWER + .57, "trim", skip="b")
    voussoirs(trim, at, 0, 9.2, .95, .26, dice=dice)
    trim.box(-1.25, 1.25, -.16, .2, BALCONY + .2, BALCONY + .35, "trim", at=at)
    for s in (-1, 1):
        trim.box(*sorted((s * .96, s * 1.3)), -.07, .05, 8.9, 9.2, "trim", at=at)
    oval(trim, at, 0, 12.15, .36, .5)
    oval(trim, Frame(-T, BACK, -90), (BACK - FRONT) / 2, 12.15, .36, .5)
    oval(trim, Frame(T, FRONT, 90), (BACK - FRONT) / 2, 12.15, .36, .5)
    roof = TOWER + .56
    gable(trim, Frame(0, FRONT - .5), 0, 2.35, roof, roof + .06, roof + 1.12, 1.3, .22, .16, "trim", frame=False)
    lathe(trim, [(0, 0), (.15, 0), (.13, .06), (0, .1)], 12, at=Matrix.Translation((0, FRONT - .5, roof + .52)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
    for sx in (-1, 1):
        for y in (FRONT + .05, BACK - .05):
            die(trim, FACE, sx * (T - .05) - .3, sx * (T - .05) + .3, y - .3, y + .3, roof, roof + .5, KNOB, 1.3)

    y, r, base, high = (FRONT + BACK) / 2, 2.55, roof + .32, 2.5
    spot = lambda a, t, out=0: Vector((math.cos(a) * (r + out) * math.cos(t), y + math.sin(a) * (r + out) * math.cos(t), base + (high + out) * math.sin(t)))
    lathe(trim, [(2.88, roof), (2.88, roof + .14), (2.78, roof + .18), (2.72, roof + .3), (2.5, roof + .36)], 40, at=Matrix.Translation((0, y, 0)))
    lathe(dome, [((r - .05) * math.cos(t), base + (high - .05) * math.sin(t)) for t in np.linspace(0, 1.45, 14)], 40, "gap", at=Matrix.Translation((0, y, 0)))
    bands = np.linspace(.03, 1.25, 10)
    for t0, t1 in zip(bands[:-1], bands[1:]):
        each = max(1, round(r * math.cos(t0) * TAU / 8 / .37))
        for i in range(8 * each):
            a = TAU * (i + .5) / (8 * each)
            p, q = spot(a, t0), spot(a, t1)
            up, along = (q - p).normalized(), Vector((-math.sin(a), math.cos(a), 0))
            wide = r * math.cos((t0 + t1) / 2) * TAU / (8 * each)
            turn = Matrix((along, up, along.cross(up))).transposed().to_4x4()
            dome.stamp(TILE, Matrix.Translation(p + along.cross(up) * .045) @ turn @ Matrix.Diagonal((wide, (q - p).length, min(wide, .36), 1)), dice.choice((.68, .82, .92, 1, 1.06, 1.16)))
    for k in range(8):
        a = TAU * k / 8
        side = Vector((-math.sin(a), math.cos(a), 0)) * .13
        line = [(spot(a, t, -.03), spot(a, t, .15)) for t in np.linspace(0, 1.3, 13)]
        for (p, q), (p1, q1) in zip(line[:-1], line[1:]):
            for pts in ([p - side, p1 - side, q1 - side, q - side], [q - side, q1 - side, q1 + side, q + side], [q + side, q1 + side, p1 + side, p + side]):
                dome.face(pts[::-1], "trim", smooth=True)
    top = base + high * math.sin(1.25) - .06
    cap = [(1.02, -.1), (1.08, .02), (1.08, .15), (.84, .2), (.6, .27), (.42, .38), (.36, .5), (.44, .56), (.44, .62), (.25, .68), (.2, .76), (.29, .87), (.31, .98), (.26, 1.1), (.12, 1.2), (.08, 1.26)]
    lathe(dome, [(x, top + z) for x, z in cap], 20, at=Matrix.Translation((0, y, 0)))
    pole = top + 1.2
    lathe(dome, [(.07, pole), (.05, 21.9), (.05, 21.95), (.12, 22.0), (.14, 22.08), (.1, 22.18), (0, 22.22)], 10, at=Matrix.Translation((0, y, 0)), shade=.8)

    flag = flags.hang("Flag", *FLAG, c, m["flag"])
    flag.matrix_world = Matrix.Translation((0, y, 21.7)) @ Matrix.Rotation(math.radians(-35), 4, "Z") @ Matrix.Translation((.06, 0, 0))      # turned to where the wind goes
    return [stone.make(c, m), trim.make(c, m, .012), dome.make(c, m, weld=False), flag]


@stage
def porch(m):
    """The entrance: one large arch, a small one on each side, a balcony on top and steps in front."""
    dice, c = random.Random(6), place("6 Porch")
    stone, trim = Part("Porch"), Part("Porch mouldings")
    at, string = Frame(0, PORCH), BALCONY - .35
    sides = [(Frame(-P, FRONT - .1, -90), 0), (Frame(P, PORCH + 1.1, 90), 0)]
    wall(stone, at, -P, P, 0, string, 1.1, [(0, 1.4, FLOOR, 3.95)])
    voussoirs(trim, at, 0, 3.95, 1.4, .3, count=11, dice=dice)
    deep = FRONT - .1 - PORCH - 1.1
    for f, _ in sides:
        wall(stone, f, 0, deep, 0, string, .6, [(deep / 2, deep / 2 - .02, FLOOR, 3.7)])
    for s in (-1, 1):
        x = sorted((s * P, s * 1.4))
        around(trim, FACE, *x, PORCH, PORCH + 1.1, 3.65, IMPOST)
        around(trim, FACE, *x, PORCH, PORCH + 1.1, 0, BASE)
    sweep(trim, [(-P, FRONT), (-P, PORCH), (P, PORCH), (P, FRONT)], STRING_PROFILE, z=string)
    trim.box(-P, P, PORCH, FRONT, string - .1, BALCONY, "trim")
    trim.box(-P + .1, P - .1, PORCH + .1, FRONT + .5, 0, FLOOR, "paving", skip="b")
    for i in range(3):
        trim.box(-1.9 - .42 * i, 1.9 + .42 * i, PORCH - .28 - .42 * i, PORCH + .1, 0, FLOOR - .15 * i, "trim", dice.uniform(.9, 1.0), skip="bk")
    top = BALCONY + 1.15
    rail(trim, at, -P + .5, P - .5, BALCONY, top, .28, 11)
    for f, _ in sides:
        rail(trim, f, *((0, deep + .54) if f is sides[0][0] else (-.54, deep)), BALCONY, top, .28, 4)
    for s in (-1, 1):
        die(trim, at, *sorted((s * (P + .02), s * (P - .56))), -.02, .56, BALCONY, top + .1, KNOB, 1.15)
    return [stone.make(c, m), trim.make(c, m, .012)]


@stage
def quay(m):
    """The stone platform: paving slabs, and two courses of blocks around it."""
    dice, c, out = random.Random(7), place("7 Quay"), Part("Paving")
    x0, x1, y0, y1 = QUAY
    rim, y, row = .8, y0 + .8, 0
    while y < y1 - rim - .2:
        deep = min(dice.uniform(.8, 1.05), y1 - rim - y)
        x = x0 + rim - dice.uniform(0, .6)
        while x < x1 - rim:
            wide = dice.uniform(.95, 1.6)
            a, b = max(x, x0 + rim), min(x + wide, x1 - rim)
            if x1 - rim - b < .4:                             # no narrow strip at the end
                b, wide = x1 - rim, 99
            hidden = a > -13.3 and b < 13.3 and y > 1.2 and y + deep < 11.4
            if b - a > .02 and not hidden:
                lift = dice.gauss(0, .007)
                out.box(a + .016, b - .016, y + .016, y + deep - .016, -.2, lift, "paving", dice.uniform(.74, 1.06), skip="b")
            x += wide
        y += deep
    out.box(x0 + .3, x1 - .3, y0 + .3, y1 - .3, -.9, -.03, "soil", skip="b")
    edge = Part("Quay edge")
    for z0, z1, off, deep, step in ((-.46, .02, 0, .82, 1.25), (-1.05, -.47, .16, .9, 1.0)):
        a, b, p, q = x0 - off, x1 + off, y0 - off, y1 + off
        for at, long in ((Frame(a, p), b - a), (Frame(b, p, 90), q - p), (Frame(b, q, 180), b - a), (Frame(a, q, -90), q - p)):
            n = round((long - deep) / step)
            cuts = [(long - deep) * (i + (dice.uniform(-.14, .14) if 0 < i < n else 0)) / n for i in range(n + 1)]
            for i, j in zip(cuts[:-1], cuts[1:]):
                edge.box(i + .012, j - .012, dice.uniform(0, .025), deep, z0, z1 + dice.uniform(-.012, .01), "paving", dice.uniform(.66, 1.0) * (1 if off == 0 else .82), at)
    return [out.make(c, m, .018, weld=False), edge.make(c, m, .035, weld=False)]


@stage
def things(m):
    """A palm in a tub, crates, an anchor, a bollard with its rope, and a stone with a mooring ring."""
    dice, c = random.Random(8), place("8 Things on the quay")
    made = []
    size = PALM_SIZE
    tub, plant, at = Part("Tub"), Part("Palm"), Matrix.Translation(PALM) @ Matrix.Rotation(dice.uniform(0, 6), 4, "Z") @ Matrix.Scale(size, 4)
    lathe(tub, [(0, 0), (.62, 0), (.84, 1.12), (.92, 1.12), (.94, 1.3), (.78, 1.3), (.76, 1.16), (0, 1.16)], 12, "crate", at, smooth=False)
    for a, b, r in ((.22, .32, .68), (.82, .92, .80)):
        lathe(tub, [(r, a), (r + .035, a), (r + .05, b), (r + .015, b)], 12, "iron", at)
    lathe(tub, [(.77, 1.18), (0, 1.22)], 12, "soil", at)
    trunk = palm_trunk(at)
    tube(plant, trunk, [(.17 - .004 * k + .02 * (k % 2)) * size for k in range(9)], 9, "bark")
    for leaf_ in palm_leaves(dice):
        palm_leaf(plant, trunk[-1], *leaf_, dice)
    made += [tub.make(c, m), plant.make(c, m, weld=False)]
    for i, (x, y, wide, deep, high, turn) in enumerate(CRATES):
        made.append(crate(f"Crate {i + 1}", Matrix.Translation((x, y, 0)) @ Matrix.Rotation(math.radians(turn), 4, "Z"), wide, deep, high, dice).make(c, m, .01, weld=False))
    made.append(anchor(ANCHOR).make(c, m, .012))

    iron, at = Part("Bollard"), Matrix.Translation(BOLLARD)
    lathe(iron, [(0, 0), (.56, 0), (.56, .08), (.42, .14), (.36, .3), (.34, .8), (.46, .95), (.5, 1.08), (.46, 1.2), (.2, 1.28), (0, 1.29)], 20, "iron", at)
    rope = Part("Rope")
    turns = [at @ Vector(((.43 + .02 * math.sin(3 * a)) * math.cos(a), (.43 + .02 * math.cos(2 * a)) * math.sin(a), .16 + .085 * a / TAU)) for a in np.linspace(0, 4.5 * TAU, 120)]
    tube(rope, turns, .05, 7, "rope")
    for k in range(4):                                        # loops that hang over the edge
        x, wide, low = -.28 + .2 * k, .36 + .05 * (k % 3), -.55 - .17 * ((k * 2) % 3)
        bends = [(x * .5 - .1, -.44, .16), (x - wide * .7, -.72, .07), (x - wide, -.93, -.02), (x - wide, -1.08 - .03 * k, low * .5), (x - wide * .5, -1.1 - .03 * k, low),
                 (x + wide * .5, -1.1 - .03 * k, low), (x + wide, -1.08 - .03 * k, low * .5), (x + wide, -.93, -.02), (x + wide * .7, -.72, .07), (x * .5 + .1, -.44, .16)]
        tube(rope, [at @ q for q in curve(bends)], .045, 7, "rope")
    made += [iron.make(c, m), rope.make(c, m, weld=False)]
    ring, at = Part("Mooring stone"), Matrix.Translation(MOORING)
    ring.box(-.5, .5, -.42, .42, 0, .5, "paving", at=at)
    ring.box(-.4, .4, -.33, .33, .5, .6, "paving", at=at)
    tube(ring, [at @ Vector((.2 * math.cos(a), -.47, .28 + .2 * math.sin(a))) for a in np.linspace(0, TAU, 21)[:-1]], .035, 8, "iron", closed=True)
    made.append(ring.make(c, m, .02))
    made.append(anchor_rope(c, m, ANCHOR))
    return made


def anchor_rope(c, m, anchor, thick=.065, loops=6):
    """A rope from the ring of the anchor to the crates at the corner. It is drawn in the air, and a simulation lets it fall."""
    tilt, hang = math.radians(-78), thick + .004              # where on the ring it is tied, from its lowest point
    out, along = Vector((math.sin(tilt), 0, -math.cos(tilt))), Vector((math.cos(tilt), 0, math.sin(tilt)))
    middle, away = Vector((0, 0, 3.42)) + out * .24, Vector((-.13, 0, -.46))          # of the ring's bar there, and from it to the lashing
    wrap = [middle + along * 2.05 * thick * (t / TAU - 1) + (out * math.cos(t) + Vector((0, 1, 0)) * math.sin(t)) * (.067 + thick) for t in np.linspace(math.pi * .5, math.pi * 3.5, 40)]
    knot = middle + away
    down = [knot + Vector((0, -hang, 0)), knot + Vector((-.005, -hang, -.16))]
    tail = [knot + Vector((-.02, hang, -.27)), knot + Vector((0, hang, 0))]
    past = middle + along * thick + out * .05 + Vector((0, .067 + 2.9 * thick, 0))     # the short end goes down outside the second turn
    tied = [anchor @ p for p in curve([*tail, past, *wrap[::3], wrap[-1], wrap[-1] * .55 + down[0] * .45 - Vector((0, .02, 0)), *down])]
    dice, x, y = random.Random(5), -15.4, -.36
    coil = [(x + (.64 + dice.uniform(-.07, .07)) * math.cos(a) + dice.uniform(-.05, .05), y + (.57 + dice.uniform(-.07, .07)) * math.sin(a) + dice.uniform(-.05, .05), .35 + .16 * a / TAU) for a in np.arange(-.9, (loops - .2) * TAU, TAU / 9)]
    fall = [(-13.72, -3.55, 2.0), (-13.95, -3.25, .9), (-14.1, -2.9, .3), (-13.75, -2.35, .25), (-13.3, -1.75, .25), (-13.75, -1.15, .25), (-14.45, -1.3, .25), coil[0]]
    end = [(-16.0, -1.1, 1.0), (-15.7, -1.65, .7), (-15.0, -1.9, .5), (-14.6, -2.4, .4)]
    line = ropes.even([*tied[:-1], *curve([tied[-1], *fall, *coil[1:], *end])], .055)
    low = anchor @ down[1]
    held = next(i for i in range(20, len(line)) if (Vector(line[i]) - low).length < .06)
    ground = ropes.solid(["Paving", "Quay edge", "Anchor", "Crate 1", "Crate 2", "Walls", "Arches and mouldings"], -17.2, -11, -6.6, 3)
    line, speed = ropes.settle(line, thick, ground, held, bend=3 * thick)
    if speed > .05:
        print(f"The rope was still moving at {speed:.2f} m/s")
    turn, side = anchor.to_3x3(), anchor.to_3x3() @ Vector((0, 1, 0))
    twine = ropes.lashing(anchor @ (knot + Vector((0, 0, -.02))), turn @ Vector((0, 0, 1)), side, (thick * 2, thick), .016, 7)
    ends = [ropes.lashing(line[i], line[i + k] - line[i], side if i > 0 else Vector((1, 0, 0)), (thick * .96, thick * .96), .016, 4) for i, k in ((1, 1), (-3, 1))]
    return ropes.spline("Anchor rope", [(line, 1, 2, 4, True), *((t, .016 / thick, 1, 1, False) for t in (twine, *ends))], thick, c, m["line"])


def curve(bends, steps=6):
    """A smooth line through these points."""
    p = [Vector(b) for b in [bends[0], *bends, bends[-1]]]
    out = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        for i in range(steps):
            t = i / steps
            out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return [*out, p[-1]]


def palm_trunk(at):
    return [at @ Vector((.08 * math.sin(z), .05 * z, 1.15 + z)) for z in np.linspace(0, 1.95, 9)]


def palm_leaves(dice):
    """Which way each leaf grows, how steeply, and how long it is."""
    for k in range(22):
        yield k * 2.39996 + dice.uniform(-.2, .2), 1.2 - 1.35 * (k / 22) ** .9 + dice.uniform(-.08, .08), dice.uniform(1.9, 2.35) * PALM_SIZE


def stalk(start, turn, lift, long, n=20):
    """The curve of a palm leaf, and the direction to its side."""
    flat = Vector((math.cos(turn), math.sin(turn), 0))
    line, p, a = [], Vector(start), lift
    for _ in range(n + 1):
        line.append(p.copy())
        p = p + (flat * math.cos(a) + Vector((0, 0, math.sin(a)))) * long / n
        a -= (.055 + .03 * max(0, math.cos(a)))
    return line, Vector((-flat.y, flat.x, 0))


def palm_leaf(out, start, turn, lift, long, dice):
    """A curved stalk with narrow leaflets on both sides, folded along the middle."""
    n = 20
    line, side = stalk(start, turn, lift, long, n)
    shade = dice.uniform(.65, 1.25)
    tube(out, line, [.028 * (1 - .8 * i / n) for i in range(n + 1)], 4, "leaves", shade * .8)
    for i in range(3, n + 1):
        t = i / n
        size = long * .30 * math.sin(math.pi * min(1, .18 + t * .78)) ** .7
        way = (line[i] - line[i - 1]).normalized()
        up = side.cross(way)
        for s in (-1, 1):
            tip = line[i] + (side * s * .84 + way * (.5 + .4 * t) - up * .0 + Vector((0, 0, -.16 - .2 * dice.random()))).normalized() * size
            mid = line[i].lerp(tip, .45) + up * .045 * size
            broad = way * .042 * (1.3 - .5 * t)
            tone = shade * dice.uniform(.8, 1.2)
            out.face([line[i] - broad * .6, line[i] + broad * .6, mid + broad, mid - broad], "leaves", shade=tone)
            out.face([mid - broad, mid + broad, tip], "leaves", shade=tone)


def crate(name, at, wide, deep, high, dice):
    out = Part(name)
    a, b, t = wide / 2, deep / 2, .05
    out.box(-a + t, a - t, -b + t, b - t, .04, high - t, "crate", .35, at)
    for side, half, far in ((0, a, b), (90, b, a), (180, a, b), (270, b, a)):
        m = at @ Matrix.Rotation(math.radians(side), 4, "Z") @ Matrix.Translation((0, -far, 0))
        n = max(4, round(high / .27))
        for i in range(n):
            out.box(-half + .03, half - .03, .02, .06, .05 + (high - .1) * i / n + .008, .05 + (high - .1) * (i + 1) / n - .008, "crate", dice.uniform(.7, 1.1), m)
        for u in (-half, half - .14, *([-.07] if half > .8 else [])):
            out.box(u, u + .14, -.015, .03, 0, high, "crate", dice.uniform(.75, 1.05), m)
        out.box(-half + .14, half - .14, -.012, .03, .03, .17, "crate", dice.uniform(.75, 1), m)
        out.box(-half + .14, half - .14, -.012, .03, high - .17, high - .03, "crate", dice.uniform(.75, 1), m)
    n = max(4, round(deep / .25))
    for i in range(n):
        out.box(-a - .03, a + .03, -b - .03 + (deep + .06) * i / n + .006, -b - .03 + (deep + .06) * (i + 1) / n - .006, high - .02, high + .035, "crate", dice.uniform(.85, 1.2), at)
    for u in (-a + .2, a - .34):
        out.box(u, u + .14, -b - .035, b + .035, high + .035, high + .075, "crate", dice.uniform(.8, 1), at)
    return out


def anchor(at):
    """A ship's anchor, standing on its crown: shank, wooden stock, two arms with flukes, and a ring."""
    out = Part("Anchor")
    go = lambda x, y, z: at @ Vector((x, y, z))
    low, high = (.24, .2, .35), (.15, .13, 3.2)               # the shank gets thinner towards the ring
    ring = lambda s: [go(-s[0], -s[1], s[2]), go(s[0], -s[1], s[2]), go(s[0], s[1], s[2]), go(-s[0], s[1], s[2])]
    a, b = ring(low), ring(high)
    for i in range(4):
        out.face([a[i], a[(i + 1) % 4], b[(i + 1) % 4], b[i]], "iron")
    out.face(b, "iron")
    arc = [(1.45 * math.sin(t), 0, 1.62 - 1.45 * math.cos(t)) for t in np.linspace(-1.12, 1.12, 17)]
    tube(out, [go(*p) for p in arc], [.14 + .14 * (1 - abs(i - 8) / 8) for i in range(17)], 8, "iron")
    for s in (-1, 1):                                         # flukes: pointed plates that face the shank
        t = 1.0 * s
        p = Vector((1.45 * math.sin(t), 0, 1.62 - 1.45 * math.cos(t)))
        way, inward = Vector((math.cos(t) * s, 0, math.sin(t) * s)), Vector((-math.sin(t), 0, math.cos(t)))
        shape = [p - way * .42, p - way * .14 + Vector((0, .46, 0)), p + way * .62, p - way * .14 - Vector((0, .46, 0))]
        near, far = [q + inward * .24 for q in shape], [q + inward * .1 for q in shape]
        out.face([go(*q) for q in near], "iron")
        out.face([go(*q) for q in far[::-1]], "iron")
        for i in range(4):
            k = (i + 1) % 4
            out.face([go(*near[i]), go(*near[k]), go(*far[k]), go(*far[i])], "iron")
    tube(out, [go(0, y, 2.85) for y in np.linspace(-1.15, 1.15, 9)], [.1, .12, .14, .16, .18, .16, .14, .12, .1], 8, "iron")
    tube(out, [go(.24 * math.sin(a), 0, 3.42 - .24 * math.cos(a)) for a in np.linspace(0, TAU, 25)[:-1]], .065, 8, "iron", closed=True)
    return out


DICE = random.Random(2)


# --- rain ---------------------------------------------------------------------------------------
GROUPS = [["Walls", "Tower", "Porch", "Gables"],             # each group has its own picture
          ["Arches and mouldings", "Tower mouldings", "Porch mouldings", "Balustrades", "Doors and windows"],
          ["Tiles", "Dome"],
          ["Paving", "Quay edge", "Mooring stone", "Bollard", "Anchor", *(f"Crate {i}" for i in range(1, 6)), "Tub"]]
OTHERS = ["Rooms", "Under the tiles"]                         # they get wet, but nobody sees it


def sunk(x, y):
    """Which way the quay falls, 1 being 2 cm a metre: outwards, but old paving has sunk here and there."""
    dice, n = np.random.default_rng(12), 14
    long, way, phase = np.geomspace(1.1, 8, n), dice.uniform(0, TAU, n), dice.uniform(0, TAU, n)
    slope = np.sin((x[:, None] * np.cos(way) + y[:, None] * np.sin(way)) / long * TAU + phase) * .26
    fall = np.stack([x / 17 * .75 + slope @ np.cos(way), (y - 4) / 10.6 * .75 + slope @ np.sin(way)], 1)
    return fall / np.maximum(1, np.linalg.norm(fall, axis=1))[:, None]


def lean(p):
    """Which way water leaves level surfaces: off the nearest side of the part that it is on. The quay has hollows."""
    x, y, z = p.T
    best = np.zeros((len(p), 2))
    for (x0, x1, y0, y1), here in (((-X, X, 0, DEEP), np.ones(len(p), bool)), ((-T - .1, T + .1, FRONT - .1, BACK + .1), (np.abs(x) < T + .8) & (y > FRONT - .8) & (y < BACK + .8) & ((z > 10.6) | (y < 0))),
                                   ((-P, P, PORCH, FRONT), (np.abs(x) < P + .4) & (y < FRONT) & (z < 8))):
        side = np.argmax(np.stack([x0 - x, x - x1, y0 - y, y - y1]), 0)
        best[here] = np.array([(-1, 0), (1, 0), (0, -1), (0, 1)], float)[side][here]
    quay = z < .1
    best[quay] = sunk(x[quay], y[quay])
    steps = (z < FLOOR - .1) & ~quay & (((y < PORCH) & (np.abs(x) < P + .3)) | (y > DEEP + .4))
    best[steps] = best[steps] * .6 + sunk(x[steps] * 1.7, y[steps] * 1.7) * .6
    return best, quay | steps


def rain(drops=1_500_000):
    """Simulates the rain and writes the pictures. Most of it comes from the sea, in front and to the left."""
    return weathering.simulate(GROUPS, OTHERS, lean, (-17.6, 17.6, -7, 15), 24, WEATHER, drops, [((.16, .26), 3), ((-.24, .14), 1.5), ((.10, -.26), 1.5)],
                               [((-15, 15, -2, 13, 8, 14), 40_000), ((-9, 7, -7, -5, -.1, 2), 20_000)], STRENGTH, (.014, .014, .014, .022), .1)


# --- light, camera and the rest -----------------------------------------------------------------
def light():
    c = place("Light and camera")
    world = bpy.data.worlds.get("Sheet") or bpy.data.worlds.new("Sheet")
    bpy.context.scene.world = world
    world.use_nodes = True
    tree = world.node_tree
    tree.nodes.clear()
    path, seen, sky, mix, out = (tree.nodes.new("ShaderNode" + k) for k in ("LightPath", "Background", "Background", "MixShader", "OutputWorld"))
    seen.inputs[0].default_value = (.0105, .0165, .027, 1)
    sky.inputs[0].default_value, sky.inputs[1].default_value = (.66, .76, 1, 1), .30
    tree.links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
    tree.links.new(sky.outputs[0], mix.inputs[1])
    tree.links.new(seen.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], out.inputs[0])
    for name, energy, colour, size, towards in (("Sun", 5.7, (1, .82, .60), .02, (.26, .78, -.66)), ("Fill", .5, (1, .86, .7), .6, (.9, .25, -.35))):
        o = bpy.data.objects.new(name, bpy.data.lights.get(name) or bpy.data.lights.new(name, "SUN"))
        o.data.energy, o.data.color, o.data.angle = energy, colour, size
        o.rotation_euler = Vector(towards).to_track_quat("-Z", "Y").to_euler()
        c.objects.link(o)
    o = bpy.data.objects.new("Sheet view", bpy.data.cameras.get("Sheet view") or bpy.data.cameras.new("Sheet view"))
    turn, down, far, focal = .7462, .2816, 196.8, 8496        # worked out from the perspective on the sheet, in its pixels
    way = Vector((math.sin(turn) * math.cos(down), math.cos(turn) * math.cos(down), -math.sin(down)))
    o.location, o.rotation_euler = Vector((0, 7, 5)) - way * far, way.to_track_quat("-Z", "Y").to_euler()
    o.data.lens, o.data.sensor_width, o.data.clip_end = focal / 1600 * 36, 36, 1000
    o.data.shift_x, o.data.shift_y = (800 - 739.7) / 1600, (720.2 - 650) / 1600
    c.objects.link(o)
    scene = bpy.context.scene
    scene.camera = o
    scene.render.resolution_x, scene.render.resolution_y = 1600, 1300
    scene.render.engine, scene.cycles.samples, scene.cycles.use_denoising = "CYCLES", 128, True
    scene.frame_start, scene.frame_end, scene.render.fps = 1, flags.LOOP, 24     # once through the movement of the flag
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"


def clear():
    """Throws away everything that is in the scene."""
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    bpy.data.orphans_purge(do_recursive=True)


def build(only=None):
    """Makes all stages, or only those named. Returns the triangles of each."""
    m, out = materials(), {}
    for make in STAGES:
        if only and make.__name__ not in only:
            continue
        made = make(m)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        out[make.__name__] = sum(sum(len(p.vertices) - 2 for p in o.evaluated_get(graph).to_mesh().polygons) for o in made)
    if all(n in bpy.data.objects for names in GROUPS for n in names):
        weathering.unwrap(GROUPS)
        c, fits = place("9 Water trails (hidden)"), weathering.fits(WEATHER, GROUPS)
        if fits:
            weathering.trails(WEATHER, c, m["water"])
        elif "Weathering" in bpy.data.node_groups:            # pictures of another shape would be nonsense
            bpy.data.node_groups["Weathering"].nodes["Amount"].outputs[0].default_value = 0
            print("The building has changed since the rain. Run this again with: -- rain")
        c.hide_viewport = c.hide_render = True
    if "Sheet view" not in bpy.data.objects or not only:
        light()
    return out


if __name__ == "__main__":
    clear()
    if sys.argv[-1] == "wind":
        frames, apart = flags.loop(flags.fly(*FLAG[1:]))
        flags.save(FLAG[0], frames)
        sys.exit(print(f"The flag repeats every {flags.LOOP} frames. Its ends were {apart * 100:.1f} cm apart before they were blended."))
    print(build())
    if sys.argv[-1] == "rain":
        rain()
    elif "--" in sys.argv:
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(sys.argv[sys.argv.index("--") + 1]).resolve()), compress=True)
        bpy.ops.file.make_paths_relative()                    # the textures, so that it opens on another computer
        bpy.ops.wm.save_mainfile(compress=True)

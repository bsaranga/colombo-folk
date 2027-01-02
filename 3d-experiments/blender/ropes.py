"""Ropes: drawn as a line, dropped by a simulation, and kept as a spline that can be edited in Blender."""
import math

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

TAU = 2 * math.pi


def even(line, step):
    """The same line with points at equal distances."""
    line = np.array([tuple(p) for p in line], float)
    long = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    spots = np.linspace(0, long[-1], round(long[-1] / step) + 1)
    return np.stack([np.interp(spots, long, line[:, i]) for i in range(3)], 1)


def solid(names, x0, x1, y0, y1):
    """The surfaces of these objects inside an area, for the rope to land on."""
    graph, points, faces = bpy.context.evaluated_depsgraph_get(), [], []
    for o in (bpy.data.objects[n] for n in names if n in bpy.data.objects):
        mesh, start = o.evaluated_get(graph).data, len(points)
        points += [o.matrix_world @ v.co for v in mesh.vertices]
        for f in mesh.polygons:
            at = [points[start + i] for i in f.vertices]
            if min(p.x for p in at) < x1 and max(p.x for p in at) > x0 and min(p.y for p in at) < y1 and max(p.y for p in at) > y0:
                faces.append([start + i for i in f.vertices])
    return BVHTree.FromPolygons(points, faces)


def settle(line, radius, tree, held, seconds=10.0, grip=.55, bend=.13, still=.003):
    """Lets a rope fall until it lies still. Returns the line, and how fast the fastest point still moves.
    held: how many points at the start are tied. grip: friction. bend: the tightest curve that the rope can make.
    Each short step moves the points by gravity, then corrects them: length, stiffness, things in the way, and the rope itself."""
    x, n, tick = line.copy(), len(line), 1 / 1000
    rest, v = np.linalg.norm(np.diff(line, axis=0), axis=1).mean(), np.zeros_like(line)
    free = np.ones(n)
    free[:held] = 0
    chains = [np.arange(s, n - 1, 2) for s in (0, 1)]
    spans = [np.array([i for i in range(n - 4) if (i % 8 < 4) == first]) for first in (True, False)]
    least = 2 * bend * math.sin(2 * rest / bend)              # how near points four apart can come
    spot, way, near = np.zeros_like(x), np.zeros_like(x), np.zeros(n, bool)
    a = b = np.zeros(0, int)
    apart = np.abs(np.subtract.outer(np.arange(n), np.arange(n)))
    upper = np.triu(apart > 2 * math.pi * bend / rest * .5, 1)
    fastest = 9.0

    def pull(i, j, length, soft=0.0, only=None):
        d = x[j] - x[i]
        now = np.linalg.norm(d, axis=1)
        push = (now - length) / np.maximum(free[i] + free[j] + soft, 1e-9) / np.maximum(now, 1e-9)
        if only is not None:
            push = push * (now < length)
        x[i] += d * (push * free[i])[:, None]
        x[j] -= d * (push * free[j])[:, None]

    for k in range(int(seconds / tick)):
        if k % 4 == 0:                                        # what is close to each point, as a small flat piece
            near[:] = False
            for i in range(held, n):
                hit, _, _, d = tree.find_nearest(x[i], radius * 1.7)
                if hit is not None and d > 1e-6:
                    near[i], spot[i], way[i] = True, hit, (x[i] - np.array(hit)) / d
        if k % 10 == 0:                                       # where the rope is close to itself
            gap = np.linalg.norm(x[:, None] - x[None], axis=2)
            a, b = np.nonzero(upper & (gap < radius * 2.6))
        was = x.copy()
        v[:, 2] -= 9.81 * tick
        v *= 1 - (.6 + 10 * max(0, k * tick / seconds - .4)) * tick      # and the swinging dies down
        x += v * (tick * free)[:, None]
        for i in spans:
            pull(i, i + 4, 4 * rest, 60.0)                    # it would rather be straight, a little
            pull(i, i + 4, least, only=True)
        for i in chains:
            pull(i, i + 1, rest)
        if len(a):
            d = x[a] - x[b]
            now = np.linalg.norm(d, axis=1)
            deep = np.maximum(2 * radius - now, 0)
            out = d / np.maximum(now, 1e-9)[:, None]
            slide = (x[a] - was[a]) - (x[b] - was[b])
            slide -= out * (slide * out).sum(1)[:, None]
            size = np.linalg.norm(slide, axis=1)
            move = out * deep[:, None] - slide * np.minimum(1, grip * deep / np.maximum(size, 1e-12))[:, None]
            both, shift, count = np.maximum(free[a] + free[b], 1e-9), np.zeros_like(x), np.zeros(n)
            np.add.at(shift, a, move * (free[a] / both)[:, None])
            np.add.at(shift, b, -move * (free[b] / both)[:, None])
            np.add.at(count, a, deep > 0)
            np.add.at(count, b, deep > 0)
            x += shift / np.maximum(count, 1)[:, None]
        i = np.nonzero(near)[0]
        deep = radius - ((x[i] - spot[i]) * way[i]).sum(1)
        i, deep = i[deep > 0], deep[deep > 0]
        x[i] += way[i] * deep[:, None]
        slide = x[i] - was[i]
        slide -= way[i] * (slide * way[i]).sum(1)[:, None]
        x[i] -= slide * np.minimum(1, grip * deep / np.maximum(np.linalg.norm(slide, axis=1), 1e-12))[:, None]
        x[:held] = line[:held]
        v = (x - was) / tick * (k * tick < seconds * .75)     # in the last quarter it only sinks into place
        speed = np.linalg.norm(v, axis=1)
        v *= np.minimum(1, 6 / np.maximum(speed, 1e-9))[:, None]
        if k % 200 == 199:
            moved = np.linalg.norm(x - mark, axis=1).max() / (199 * tick) if k > 200 else 9.0
            fastest = float(moved)
            if fastest < still:
                break
        if k % 200 == 0:
            mark = x.copy()
    return x, fastest


def strands(name, radius, collection):
    """The outline of a rope of three strands, cut across."""
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "2D"
    s = curve.splines.new("POLY")
    s.points.add(11)
    for i, p in enumerate(s.points):
        off = math.radians((i % 4) * 30 - 60)                 # from the middle of a strand
        r = radius * (.56 if i % 4 == 0 else .536 * math.cos(off) + math.sqrt(.464 ** 2 - (.536 * math.sin(off)) ** 2))
        p.co = (r * math.cos(TAU * i / 12), r * math.sin(TAU * i / 12), 0, 1)
    s.use_cyclic_u = True
    o = bpy.data.objects.new(name, curve)
    collection.objects.link(o)
    o.hide_viewport = o.hide_render = True
    return o


def spline(name, lines, radius, collection, material, lay=3.4):
    """One object from several lines: [(points, thickness, every how many points, pieces between two, whether its strands are twisted)].
    lay: widths of rope for one turn of the strands."""
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions, curve.twist_mode = "3D", "MINIMUM"
    curve.bevel_mode, curve.bevel_object, curve.use_fill_caps = "OBJECT", strands(name + " outline", radius, collection), True
    for points, thick, every, pieces, twisted in lines:
        points = np.asarray(points)
        points = points[np.unique(np.linspace(0, len(points) - 1, max(2, round((len(points) - 1) / every) + 1)).round().astype(int))]
        long = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
        s = curve.splines.new("BEZIER")
        s.bezier_points.add(len(points) - 1)
        s.resolution_u, s.tilt_interpolation, s.use_smooth = pieces, "LINEAR", True
        for p, at, far in zip(s.bezier_points, points, long):
            p.co, p.radius = at, thick
            p.tilt = (far - long[-1] / 2) / (lay * 2 * radius * thick) * TAU if twisted else 0      # Blender allows 60 turns each way
            p.handle_left_type = p.handle_right_type = "AUTO"
    curve.materials.append(material)
    o = bpy.data.objects.new(name, curve)
    collection.objects.link(o)
    return o


def lashing(at, along, side, wide, thin, turns):
    """Twine wound round one rope or two that lie side by side. wide: half the size across, as (along side, the other way)."""
    at, along, side = Vector(at), Vector(along).normalized(), Vector(side)
    side = (side - along * side.dot(along)).normalized()
    other = along.cross(side)
    return [at + along * thin * 2.05 * (t / TAU - turns / 2) + side * math.cos(t) * (wide[0] + thin) + other * math.sin(t) * (wide[1] + thin) for t in np.linspace(0, TAU * turns, turns * 10 + 1)]

"""Collects triangles by material and writes them as a .glb file.

Building space: x to the right along the entrance front, y into the building, z up, in metres.
The file is glTF: y up, with the entrance facing +Z. Materials are names only; the pictures are shared
by all buildings and live in viewer/library.
"""
from __future__ import annotations

import json
import math
import struct

import numpy as np

from geometry import triangles


def linear(colour):
    """'#rrggbb' to linear light, which is what vertex colours are in."""
    c = np.array([int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


WHITE = np.ones(3)


class Mesh:
    def __init__(self):
        self.pieces = {}                                  # material: [(at, normal, uv, colour, index)]

    def add(self, material, at, normal, uv, colour, index):
        """Arrays of n corners, and n x 3 corner numbers. colour: one, or one per corner; a fourth value is opacity."""
        at, normal, uv, index = np.asarray(at, float), np.asarray(normal, float), np.asarray(uv, float), np.asarray(index, int).reshape(-1, 3)
        colour = np.broadcast_to(np.asarray(colour, float), (len(at), np.shape(colour)[-1]))
        if colour.shape[1] == 3:
            colour = np.column_stack([colour, np.ones(len(at))])
        self.pieces.setdefault(material, []).append((at, normal, uv, colour, index))

    def quad(self, material, corners, uv, colour, normals=None):
        """Four corners, anticlockwise seen from outside."""
        a, b, c, d = np.asarray(corners, float)
        n = np.cross(c - a, d - b)
        size = np.linalg.norm(n)
        if size < 1e-9:
            return
        self.add(material, [a, b, c, d], normals if normals is not None else [n / size] * 4, uv, colour, [[0, 1, 2], [0, 2, 3]])

    def area(self, material, shape, lift, uv, colour, flip=False, normal=None):
        """Fill a flat polygon. lift(p) gives the point in space, uv(p) the place in the picture."""
        found = triangles(shape)
        if not found:
            return
        spots, index = {}, []
        for t in found:
            index.append([spots.setdefault((round(p[0], 4), round(p[1], 4)), len(spots)) for p in (t[::-1] if flip else t)])
        points = list(spots)
        at = np.array([lift(p) for p in points], float)
        if normal is None:
            a, b, c = at[np.array(index)].transpose(1, 0, 2)
            normal = np.cross(b - a, c - a).sum(0)        # of all triangles: a single one may be a sliver
            size = np.linalg.norm(normal)
            if size < 1e-9:
                return
            normal = normal / size
        colours = np.array([colour(p) for p in points]) if callable(colour) else colour
        self.add(material, at, np.broadcast_to(normal, at.shape), [uv(p) for p in points], colours, index)

    def triangle_count(self):
        return sum(len(p[4]) for group in self.pieces.values() for p in group)

    def bounds(self):
        at = np.concatenate([p[0] for group in self.pieces.values() for p in group])
        return at.min(0), at.max(0)

    def glb(self, name, extras, pictures=True):
        """The file's bytes: one mesh with one primitive per material. pictures: False leaves out where they go."""
        data, views, accessors, primitives, materials = bytearray(), [], [], [], []

        def store(array, kind, component, target, normalized=False, limits=False):
            array = np.ascontiguousarray(array)           # row by row, so that the stride below is right
            while len(data) % 4:
                data.append(0)
            views.append({"buffer": 0, "byteOffset": len(data), "byteLength": array.nbytes, "target": target, **({"byteStride": array.strides[0]} if target == 34962 else {})})
            data.extend(array.tobytes())
            accessors.append({"bufferView": len(views) - 1, "componentType": component, "count": len(array), "type": kind, **({"normalized": True} if normalized else {}),
                              **({"min": array.min(0).tolist(), "max": array.max(0).tolist()} if limits else {})})
            return len(accessors) - 1

        for material in sorted(self.pieces):
            group = self.pieces[material]
            at, normal, uv, colour = (np.concatenate([p[i] for p in group]) for i in range(4))
            starts = np.cumsum([0] + [len(p[0]) for p in group[:-1]])
            index = np.concatenate([p[4] + s for p, s in zip(group, starts)])
            turn = lambda v: np.column_stack([v[:, 0], v[:, 2], -v[:, 1]])
            normals = np.zeros((len(at), 4), np.int8)
            normals[:, :3] = np.round(turn(normal) * 127)
            wide = len(at) > 65535
            materials.append({"name": material, "pbrMetallicRoughness": {"metallicFactor": 0}})
            primitives.append({
                "material": len(materials) - 1,
                "attributes": {
                    "POSITION": store(turn(at).astype("<f4"), "VEC3", 5126, 34962, limits=True),
                    "NORMAL": store(normals, "VEC3", 5120, 34962, normalized=True),       # three bytes, padded to four
                    **({"TEXCOORD_0": store(np.column_stack([uv[:, 0], 1 - uv[:, 1]]).astype("<f4"), "VEC2", 5126, 34962)} if pictures else {}),
                    "COLOR_0": store(np.round(np.clip(colour, 0, 1) * 255).astype(np.uint8), "VEC4", 5121, 34962, normalized=True)},
                "indices": store(index.ravel().astype("<u4" if wide else "<u2"), "SCALAR", 5125 if wide else 5123, 34963)})
        while len(data) % 4:
            data.append(0)
        head = json.dumps({
            "asset": {"version": "2.0", "generator": "colombo-commons building generator"},
            "extensionsUsed": ["KHR_mesh_quantization"], "extensionsRequired": ["KHR_mesh_quantization"],
            "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": name, "mesh": 0, "extras": extras}],
            "meshes": [{"name": name, "primitives": primitives}], "materials": materials,
            "buffers": [{"byteLength": len(data)}], "bufferViews": views, "accessors": accessors}, separators=(",", ":")).encode()
        head += b" " * (-len(head) % 4)
        return struct.pack("<4sII", b"glTF", 2, 28 + len(head) + len(data)) + struct.pack("<I4s", len(head), b"JSON") + head + struct.pack("<I4s", len(data), b"BIN\0") + bytes(data)


def offsets(path, closed):
    """Per corner of a path in the plane: how to move it so that the path shifts 1 to the right."""
    n, out = len(path), []
    for i in range(n):
        sides = []
        for a, b in ((i - 1, i), (i, i + 1)):
            if closed or (a >= 0 and b < n):
                p, q = path[a % n], path[b % n]
                size = math.dist(p, q) or 1
                sides.append(((q[1] - p[1]) / size, (p[0] - q[0]) / size))
        one, two = sides[0], sides[-1]
        k = 1 + one[0] * two[0] + one[1] * two[1]
        out.append(((one[0] + two[0]) / max(k, .15), (one[1] + two[1]) / max(k, .15)))
    return out

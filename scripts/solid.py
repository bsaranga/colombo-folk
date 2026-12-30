"""A very small 3D kit: build a model from simple solids, then draw it from the map's
camera as flat colours with dark outlines. Used by landmark-guides.py.

Model coordinates are metres. a runs east and b north, both turned anticlockwise by
`turn` degrees; z is height. A depth buffer sorts out what is in front of what, so
solids can be added in any order. Requires Pillow, numpy, scipy and shapely.
"""
import math

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from shapely.geometry import Polygon, box
from shapely.geometry.polygon import orient

from geo_transform import ACROSS, RISE, UP

SMOOTH = 2
LINE = (74, 56, 44)


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


class Model:
    def __init__(self, turn=0, origin=(0, 0)):
        """origin: where a = b = 0 lies, in model directions from the landmark's anchor."""
        self.cos, self.sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        self.origin, self.faces, self.groups = origin, [], 0

    def group(self):
        self.groups += 1
        return self.groups

    def ground(self, a, b):
        a, b = a + self.origin[0], b + self.origin[1]
        return a * self.cos - b * self.sin, a * self.sin + b * self.cos

    # --- faces ---------------------------------------------------------------
    def face(self, points, colour, group=None, lift=0, holes=()):
        """A flat polygon. lift moves it towards the viewer, for details on a wall."""
        world = lambda ps: np.array([(*self.ground(a, b), z) for a, b, z in ps], float)
        self.faces.append((world(points), [world(h) for h in holes], rgb(colour), group or self.group(), lift))

    # --- solids --------------------------------------------------------------
    def prism(self, shape, z0, z1, wall, top=None):
        shape = orient(shape if hasattr(shape, "exterior") else box(*shape))
        for ring in (shape.exterior, *shape.interiors):
            pts, last, group = list(ring.coords), None, None
            for p, q in zip(pts, pts[1:]):
                heading = math.atan2(q[1] - p[1], q[0] - p[0])
                bend = 9 if last is None else abs((heading - last + math.pi) % (2 * math.pi) - math.pi)
                group = self.group() if bend > .5 else group     # gentle bends read as one curved wall
                self.face([(*p, z0), (*q, z0), (*q, z1), (*p, z1)], wall, group)
                last = heading
        self.face([(*p, z1) for p in shape.exterior.coords[:-1]], top or wall,
                  holes=[[(*p, z1) for p in r.coords[:-1]] for r in shape.interiors])

    def block(self, shape, z0, z1, wall, roof, rim=1.2, belts=()):
        """A building with a flat roof behind a low parapet; belts are projecting courses."""
        shape = shape if hasattr(shape, "exterior") else box(*shape)
        inner = shape.buffer(-.9, join_style=2)
        self.prism(shape, z0, z1 - rim, wall, roof)
        self.prism(Polygon(shape.exterior, [inner.exterior.coords]), z1 - rim, z1, wall)
        for z in belts:
            self.prism(Polygon(shape.buffer(.5, join_style=2).exterior, [inner.exterior.coords]), z, z + .7, wall)

    def lathe(self, a, b, profile, colour, sides=32, turn=0):
        """Spin a profile [(radius, z), ...] around an axis. colour may be a function
        of (band, side)."""
        ring = [(math.cos(2 * math.pi * (i + turn) / sides), math.sin(2 * math.pi * (i + turn) / sides)) for i in range(sides + 1)]
        for band, ((r0, z0), (r1, z1)) in enumerate(zip(profile, profile[1:])):
            groups = {}
            for i in range(sides):
                c = colour(band, i) if callable(colour) else colour
                (x0, y0), (x1, y1) = ring[i], ring[i + 1]
                pts = [(a + x0 * r0, b + y0 * r0, z0), (a + x1 * r0, b + y1 * r0, z0), (a + x1 * r1, b + y1 * r1, z1), (a + x0 * r1, b + y0 * r1, z1)]
                pts = pts[:3] if r1 == 0 else pts[1:] if r0 == 0 else pts
                self.face(pts, c, groups.setdefault(c, None) or groups.__setitem__(c, self.group()) or groups[c])
        r, z = profile[-1]
        if r:
            self.face([(a + x * r, b + y * r, z) for x, y in ring[:-1]], colour(len(profile) - 2, 0) if callable(colour) else colour)

    def dome(self, a, b, r, z, height, colour, sides=24, bulge=0, tip=True):
        """bulge > 0 gives an onion dome."""
        steps = [i / 8 for i in range(9)]
        profile = [(r * (math.cos(t * math.pi / 2) + bulge * math.sin(t * math.pi)), z + height * math.sin(t * math.pi / 2)) for t in steps[:-1]]
        self.lathe(a, b, [*profile, (r * .06, z + height)], colour, sides)
        if tip:
            self.lathe(a, b, [(r * .1, z + height), (r * .03, z + height * 1.45)], colour if not callable(colour) else colour(0, 0), 6)

    def column(self, a, b, z0, z1, r, colour):
        h = min(1.0, (z1 - z0) * .1)
        self.prism((a - r * 1.4, b - r * 1.4, a + r * 1.4, b + r * 1.4), z0, z0 + h * .7, colour)
        self.lathe(a, b, [(r, z0 + h * .7), (r * .88, z1 - h)], colour, 12)
        self.prism((a - r * 1.5, b - r * 1.5, a + r * 1.5, b + r * 1.5), z1 - h, z1, colour)

    def columns(self, p, q, count, z0, z1, r, colour):
        for i in range(count):
            t = i / (count - 1)
            self.column(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, z0, z1, r, colour)

    def gable(self, rect, z, ridge, roof, along="a", over=.8, wall=None):
        a0, b0, a1, b1 = rect
        a0, b0, a1, b1 = a0 - over, b0 - over, a1 + over, b1 + over
        if along == "a":
            m = (b0 + b1) / 2
            self.face([(a0, b0, z), (a1, b0, z), (a1, m, ridge), (a0, m, ridge)], roof)
            self.face([(a0, b1, z), (a1, b1, z), (a1, m, ridge), (a0, m, ridge)], roof)
            ends = [[(a, b0, z), (a, b1, z), (a, m, ridge)] for a in (a0, a1)]
        else:
            m = (a0 + a1) / 2
            self.face([(a0, b0, z), (a0, b1, z), (m, b1, ridge), (m, b0, ridge)], roof)
            self.face([(a1, b0, z), (a1, b1, z), (m, b1, ridge), (m, b0, ridge)], roof)
            ends = [[(a0, b, z), (a1, b, z), (m, b, ridge)] for b in (b0, b1)]
        for e in ends:
            self.face(e, wall or roof)

    def hip(self, rect, z, ridge, roof, over=1, inset=None, trim=None):
        a0, b0, a1, b1 = rect
        a0, b0, a1, b1 = a0 - over, b0 - over, a1 + over, b1 + over
        if trim:
            self.prism((a0, b0, a1, b1), z - .5, z, trim)
        half = min(a1 - a0, b1 - b0) / 2 if inset is None else inset
        ma, mb = (a0 + a1) / 2, (b0 + b1) / 2
        s, e = ((a0 + half, mb, ridge), (a1 - half, mb, ridge)) if a1 - a0 >= b1 - b0 else ((ma, b0 + half, ridge), (ma, b1 - half, ridge))
        c = [(a0, b0, z), (a1, b0, z), (a1, b1, z), (a0, b1, z)]
        sides = [[c[0], c[1], e, s], [c[1], c[2], e], [c[2], c[3], s, e], [c[3], c[0], s]] if a1 - a0 >= b1 - b0 else \
                [[c[0], c[1], s], [c[1], c[2], e, s], [c[2], c[3], e], [c[3], c[0], s, e]]
        for side in sides:
            self.face(side, roof)

    def steps(self, rect, z0, z1, count, colour, up):
        """up: the direction you climb, one of 'a', '-a', 'b', '-b'."""
        a0, b0, a1, b1 = rect
        for i in range(count):
            t, z = i / count, z0 + (z1 - z0) * (i + 1) / count
            self.prism({"a": (a0 + (a1 - a0) * t, b0, a1, b1), "-a": (a0, b0, a1 - (a1 - a0) * t, b1),
                        "b": (a0, b0 + (b1 - b0) * t, a1, b1), "-b": (a0, b0, a1, b1 - (b1 - b0) * t)}[up],
                       z0, z, colour)

    # --- wall details ----------------------------------------------------------
    def openings(self, p, q, z0, z1, count, width, colour, arch=False, margin=0):
        """Evenly spaced windows or doors on the wall from p to q, left to right as seen
        from outside."""
        length = math.dist(p, q)
        da, db = (q[0] - p[0]) / length, (q[1] - p[1]) / length
        bay = (length - 2 * margin) / count
        for i in range(count):
            s = margin + bay * (i + .5)
            outline = [(-width / 2, z0), (width / 2, z0)]
            if arch:
                spring = z1 - width / 2
                outline += [(width / 2 * math.cos(t), spring + width / 2 * math.sin(t)) for t in np.linspace(0, math.pi, 9)]
            else:
                outline += [(width / 2, z1), (-width / 2, z1)]
            self.face([(p[0] + da * (s + x), p[1] + db * (s + x), z) for x, z in outline], colour, lift=.25)

    def fenestrate(self, shape, rows, spacing, width, colour, arch=False, shortest=None):
        """Windows on every wall of a footprint."""
        pts = list(orient(shape if hasattr(shape, "exterior") else box(*shape)).exterior.coords)
        for p, q in zip(pts, pts[1:]):
            length = math.dist(p, q)
            if length < (shortest or spacing):
                continue
            for z0, z1 in rows:
                self.openings(p, q, z0, z1, max(1, round(length / spacing)), width, colour, arch)

    def bands(self, shape, z0, z1, step, height, colour, lift=.12):
        """Horizontal stripes right round a footprint."""
        pts = list(orient(shape if hasattr(shape, "exterior") else box(*shape)).exterior.coords)
        z = z0
        while z + height <= z1 + 1e-6:
            group = self.group()
            for p, q in zip(pts, pts[1:]):
                self.face([(*p, z), (*q, z), (*q, z + height), (*p, z + height)], colour, group, lift)
            z += step

    # --- drawing -----------------------------------------------------------------
    def draw(self, background, pixels=1_350_000, margin=44):
        """Returns the picture, its size, pixels per map unit and the anchor's pixel."""
        flat = lambda p: np.stack([(p[:, 0] - p[:, 1]) * ACROSS, -(p[:, 0] + p[:, 1]) * UP - p[:, 2] * RISE], 1)
        everything = np.concatenate([flat(p) for p, *_ in self.faces])
        low, high = everything.min(0), everything.max(0)
        w, h = high - low
        ratio = min(max(w / h, .32), 2.2)
        size = [max(16 * round(math.sqrt(pixels * r) / 16), 16) for r in (ratio, 1 / ratio)]
        scale = min((size[0] - 2 * margin) / w, (size[1] - 2 * margin) / h)
        shift = np.array(size) / 2 - (low + high) / 2 * scale

        W, H = size[0] * SMOOTH, size[1] * SMOOTH
        image = np.zeros((H, W, 3), np.uint8)
        image[:] = rgb(background)
        depth, owner = np.full((H, W), np.inf), np.zeros((H, W), np.int32)
        view = np.array([.5, .5, -math.sqrt(.5)])                 # the way the camera looks
        light = np.array([-.75, .1, .65])
        for points, holes, colour, group, lift in self.faces:
            px = (flat(points) * scale + shift) * SMOOTH
            area = abs(np.dot(px[:, 0], np.roll(px[:, 1], 1)) - np.dot(px[:, 1], np.roll(px[:, 0], 1))) / 2
            if area < 1:
                continue
            x0, y0 = np.maximum(np.floor(px.min(0)).astype(int) - 1, 0)
            x1, y1 = np.minimum(np.ceil(px.max(0)).astype(int) + 2, (W, H))
            mask = Image.new("1", (x1 - x0, y1 - y0))
            pen = ImageDraw.Draw(mask)
            pen.polygon([tuple(p - (x0, y0)) for p in px], fill=1)
            for hole in holes:
                pen.polygon([tuple(p - (x0, y0)) for p in (flat(hole) * scale + shift) * SMOOTH], fill=0)
            plane = np.linalg.lstsq(np.column_stack([px, np.ones(len(px))]), points @ view, rcond=None)[0]
            yy, xx = np.mgrid[y0:y1, x0:x1]
            z = plane[0] * xx + plane[1] * yy + plane[2] - lift
            here = np.asarray(mask) & (z < depth[y0:y1, x0:x1] - 1e-3)
            normal = np.zeros(3)                                   # Newell's method
            for p, q in zip(points, np.roll(points, -1, 0)):
                normal += np.cross(p, q)
            normal /= np.linalg.norm(normal) or 1
            normal *= -1 if normal @ view > 0 else 1
            shade = .70 + .36 * max(normal @ light, 0)
            image[y0:y1, x0:x1][here] = np.clip(np.array(colour) * shade, 0, 255)
            depth[y0:y1, x0:x1][here] = z[here]
            owner[y0:y1, x0:x1][here] = group
        edge = np.zeros((H, W), bool)
        edge[:, 1:] |= owner[:, 1:] != owner[:, :-1]
        edge[1:] |= owner[1:] != owner[:-1]
        image[ndimage.binary_dilation(edge, iterations=1)] = LINE
        picture = Image.fromarray(image).resize(size, Image.LANCZOS)
        return picture, size, float(scale), [round(float(v), 1) for v in shift]

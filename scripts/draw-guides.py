#!/usr/bin/env python3
"""Draw guide pictures for an image model to paint over.

out:  data/assets/guides/*.png

Image models ignore angles given in words but follow a drawing closely. Each guide
shows a plain building from the map's exact camera angle. The printed corners are
the "left", "front" and "right" for data/assets/sprites.json, as long as the finished
picture keeps the guide's size and framing.

Buildings are drawn in their own metres: a runs along the right-hand wall, b along the
left-hand wall, z is height. "turn" is as in sprites.json. Requires Pillow.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

from geo_transform import RISE, ground_to_world

OUT = Path(__file__).resolve().parent.parent / "data" / "assets" / "guides"
SMOOTH = 3          # drawn this much larger, then reduced
MARGIN = 75
LIGHT, SHADED = "#eee2c9", "#cdbfa3"                         # left wall, right wall
ROOF_LIT, ROOF, ROOF_SHADED = "#d98f6e", "#c97a5a", "#a95c43"
OPENING, SHUTTER, GRASS = "#6f5d4c", "#7d9a8c", "#a9c97f"


class Guide:
    def __init__(self, length, width, height, size, turn=0, extent=None):
        self.length, self.width, self.size = length, width, size
        self.cos, self.sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        self.scale, self.shift = 1, (0, 0)
        # extent: outermost points, for a building that does not fill its rectangle
        extent = extent or [(a, b, z) for a in (0, length) for b in (0, width) for z in (0, height)]
        box = [self.at(*p) for p in extent]
        xs, ys = zip(*box)
        self.scale = min((size[0] - 2 * MARGIN) / (max(xs) - min(xs)), (size[1] - 2 * MARGIN) / (max(ys) - min(ys)))
        self.shift = tuple((s - (min(v) + max(v)) * self.scale) / 2 for s, v in zip(size, (xs, ys)))
        self.image = Image.new("RGB", (size[0] * SMOOTH, size[1] * SMOOTH), "white")
        self.draw = ImageDraw.Draw(self.image)

    def at(self, a, b, z=0):
        x, y = ground_to_world(a * self.cos - b * self.sin, a * self.sin + b * self.cos)
        return x * self.scale + self.shift[0], (y - z * RISE) * self.scale + self.shift[1]

    def face(self, colour, *corners):
        pts = [tuple(v * SMOOTH for v in self.at(*c)) for c in corners]
        self.draw.polygon(pts, fill=colour)
        self.draw.line([*pts, pts[0]], fill="#5b4636", width=2 * SMOOTH, joint="curve")

    def left(self, colour, b0, b1, z0, z1):
        """A rectangle on the left-hand wall."""
        self.face(colour, (0, b0, z0), (0, b1, z0), (0, b1, z1), (0, b0, z1))

    def right(self, colour, a0, a1, z0, z1):
        """A rectangle on the right-hand wall."""
        self.face(colour, (a0, 0, z0), (a1, 0, z0), (a1, 0, z1), (a0, 0, z1))

    def west(self, colour, a, b0, b1, z0, z1):
        """A rectangle facing the same way as the left-hand wall, a metres in."""
        self.face(colour, (a, b0, z0), (a, b1, z0), (a, b1, z1), (a, b0, z1))

    def south(self, colour, b, a0, a1, z0, z1):
        """A rectangle facing the same way as the right-hand wall, b metres in."""
        self.face(colour, (a0, b, z0), (a1, b, z0), (a1, b, z1), (a0, b, z1))

    def top(self, colour, a0, a1, b0, b1, z):
        self.face(colour, (a0, b0, z), (a1, b0, z), (a1, b1, z), (a0, b1, z))

    def save(self, name, corners=None):
        """corners: left, front and right ground corners, if not those of the rectangle."""
        OUT.mkdir(parents=True, exist_ok=True)
        self.image.resize(self.size, Image.LANCZOS).save(OUT / f"{name}.png")
        ends = [self.at(*c) for c in corners or [(0, self.width), (0, 0), (self.length, 0)]]
        left, front, right = ends
        angle = lambda p: math.degrees(math.atan2(front[1] - p[1], abs(p[0] - front[0])))
        print(f"{name}: {self.size}, corners {[[round(v) for v in p] for p in ends]}, "
              f"edges {angle(left):.1f} and {angle(right):.1f} degrees")


def dutch_hospital():
    length, width, eaves, ridge = 63.4, 37.4, 3.6, 7.5
    a0, b0, a1, b1 = 10.6, 14.7, 50, 26.1                        # courtyard
    r0, s0, r1, s1 = a0 / 2, b0 / 2, (a1 + length) / 2, (b1 + width) / 2   # ridges, mid-wing
    g = Guide(length, width, ridge, (1536, 1024), turn=-9.7)
    g.face(GRASS, (a0, b0), (a1, b0), (a1, b1), (a0, b1))
    g.face(SHADED, (a0, b1), (a1, b1), (a1, b1, eaves), (a0, b1, eaves))
    g.face(LIGHT, (a1, b0), (a1, b1), (a1, b1, eaves), (a1, b0, eaves))
    # Each wing has an outer and an inner roof slope. Far wings first.
    outer = [(0, 0), (length, 0), (length, width), (0, width)]
    inner = [(a0, b0), (a1, b0), (a1, b1), (a0, b1)]
    ridges = [(r0, s0), (r1, s0), (r1, s1), (r0, s1)]

    def slope(edge, i, colour):
        j = (i + 1) % 4
        g.face(colour, (*edge[i], eaves), (*edge[j], eaves), (*ridges[j], ridge), (*ridges[i], ridge))

    slope(outer, 2, ROOF); slope(outer, 1, ROOF)
    slope(inner, 2, ROOF_SHADED); slope(inner, 1, ROOF_LIT)
    g.left(LIGHT, 0, width, 0, eaves)
    g.right(SHADED, 0, length, 0, eaves)
    for i in range(15):
        bay = length / 15
        g.right(OPENING, i * bay + .8, (i + 1) * bay - .3, .25, 3)
    for i in range(6):
        bay = width / 6
        g.left(SHUTTER, i * bay + 2.3, i * bay + 3.9, .9, 2.8)
    slope(inner, 3, ROOF); slope(inner, 0, ROOF)
    slope(outer, 3, ROOF_LIT); slope(outer, 0, ROOF_SHADED)
    g.save("dutch-hospital")


def independence_memorial_hall():
    """Hall footprint from OpenStreetMap (way 1078848223). The stone base around it and
    all heights are judged from photographs. a runs from the long side facing the
    viewer to the back, b along that side."""
    lit, shade, trim, dark = "#d3cab8", "#a0978a", "#e4dccb", "#40352c"
    column, column_dark = "#c2ad8a", "#8d7858"
    tile, tile_lit, tile_dark = "#bf5f42", "#cf7352", "#96452f"
    depth, length = 22.2, 54.5
    out, floor, eaves, ridge, over = 4.5, 3.2, 8.6, 15.8, 1.4
    a0, a1, b0, b1 = -out, depth + out, -out, length + out       # stone base
    mid = length / 2
    g = Guide(depth, length, ridge, (1536, 864), turn=35.9, extent=[
        (a0, b0, 0), (a0, b1, 0), (a1, b0, 0), (a1, b1, floor), (depth / 2, 9, ridge + 1.5),
        (depth / 2, length - 9, ridge + 1.5), (a0 - 5, mid, 0)])

    def pot(a, b, z):
        x, y = (v * SMOOTH for v in g.at(a, b, z))
        r = 1.25 * g.scale * SMOOTH
        g.draw.ellipse((x - r, y - 1.75 * r, x + r, y), fill=trim, outline="#5b4636", width=2 * SMOOTH)
        g.draw.ellipse((x - .5 * r, y - 2.05 * r, x + .5 * r, y - 1.6 * r), fill=shade, outline="#5b4636", width=2 * SMOOTH)

    def pillar(a, b, size, colour, side, wide=0):
        for w, low, high in ((size, floor, eaves), (size + wide, floor, floor + .5), (size + wide, eaves - 2.6, eaves)):
            if w == size or wide:
                g.south(side, b - w / 2, a, a + w, low, high)
                g.west(colour, a, b - w / 2, b + w / 2, low, high)

    # Stone base with recessed panels, and steps in the middle of the long side.
    g.top(trim, a0, a1, b0, b1, floor)
    g.south(shade, b0, a0, a1, 0, floor)
    g.west(lit, a0, b0, b1, 0, floor)
    for z in (.5, floor):
        g.west(trim, a0, b0, b1, z - .35, z)
        g.south(trim, b0, a0, a1, z - .35, z)
    for i in range(12):
        size = (b1 - b0) / 12
        if i not in (5, 6):
            g.west(shade, a0, b0 + i * size + 1, b0 + (i + 1) * size - 1, 1.1, 2.3)
    g.top(lit, -.8, depth + .8, -.8, length + .8, floor + .05)
    pot(a1 - 1.5, b1 - 1.5, floor)

    # The open hall: dark inside, solid piers at the corners, columns between them.
    g.south(dark, 1, 1, depth - 1, floor, eaves)
    g.west(dark, 1, 1, length - 1, floor, eaves)
    for a in (17, 13, 9, 5):
        pillar(a, 0.6, 1, column, column_dark, .4)
    for i in reversed(range(13)):
        pillar(0, 5.6 + i * (length - 11.2) / 12, 1.15, column, column_dark, .7)
    for b in (length - 1.7, 1.7):
        pillar(0, b, 3.4, lit, shade)

    # Hipped roof with a pale trim along the eaves.
    e0, e1, f0, f1 = -over, depth + over, -over, length + over
    top0, top1 = (depth / 2, 9, ridge), (depth / 2, length - 9, ridge)
    g.face(tile, (e1, f0, eaves), (e1, f1, eaves), top1, top0)
    g.face(tile, (e0, f1, eaves), (e1, f1, eaves), top1)
    g.face(tile_dark, (e0, f0, eaves), (e1, f0, eaves), top0)
    g.face(tile_lit, (e0, f0, eaves), (e0, f1, eaves), top1, top0)
    g.south("#f7f3ea", f0, e0, e1, eaves - .5, eaves)
    g.west("#f7f3ea", e0, f0, f1, eaves - .5, eaves)
    for a, b, z in (top0, top1):
        g.west(tile_dark, a, b - .2, b + .2, z, z + 1.5)

    n = 6
    for i in reversed(range(n)):
        a, z = a0 - 5 + i * 5 / n, i * floor / n
        g.south(shade, mid - 3, a, a0, z, z + floor / n)
        g.top(trim, a, a + 5 / n, mid - 3, mid + 3, z + floor / n)
        g.west(lit, a, mid - 3, mid + 3, z, z + floor / n)
    pot(a0 + 1.5, b1 - 1.5, floor)
    pot(a0 + 1.5, b0 + 1.5, floor)
    g.save("independence-memorial-hall", [(a0, b1), (a0, b0), (a1, b0)])


dutch_hospital()
independence_memorial_hall()

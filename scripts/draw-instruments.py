#!/usr/bin/env python3
"""The wooden compass and the frame of the map that lie over the game, drawn from the teak of the buildings.

in:   3d-experiments/viewer/library/teak_base.webp   the wood
      data/fonts/LibreCaslonText.ttf                 the letters (SIL Open Font License)
out:  web/wwwroot/instruments/compass-case.webp      a ring of teak with a brass rim; the mark at the top is where the view looks
      web/wwwroot/instruments/compass-card.webp      the inlaid rose, which turns under it
      web/wwwroot/instruments/map-frame.webp         the frame of the map

    python3 scripts/draw-instruments.py

Shapes are given as heights, and light from the upper left does the rest. Lengths are shares of half a picture."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
WOOD, FONT = ROOT / "3d-experiments/viewer/library/teak_base.webp", ROOT / "data/fonts/LibreCaslonText.ttf"
OUT = ROOT / "web/wwwroot/instruments"
FINE = 3                                                  # drawn this many times larger, then made smaller
LIGHT = np.array([-.48, -.62, .62]) / np.linalg.norm([-.48, -.62, .62])
TEAK, WALNUT, SATINWOOD, MAPLE, PADAUK = (118, 66, 34), (58, 32, 18), (205, 158, 98), (238, 208, 152), (158, 46, 26)
CASE, RIM, CARD = .985, .80, .75                          # radius of the case, of the brass rim, and of what is seen of the card
LETTERS = .50                                             # the letters stand between this radius and the rim

grain = np.asarray(Image.open(WOOD).convert("L")).astype(float)
grain = np.clip(1 + (grain / ndimage.gaussian_filter(grain, 60, mode="wrap") - 1) * .75, .4, 1.6)


def field(size):
    """x to the right and y down, from -1 to 1, at each pixel."""
    line = (np.arange(size) + .5) / size * 2 - 1
    return np.meshgrid(line, line)


def wood(x, y, turn, colour, shift=0, scale=330):
    """Wood of this colour with its grain along `turn`, in degrees from the x axis."""
    a = np.radians(turn)
    along, across = x * np.cos(a) + y * np.sin(a), -x * np.sin(a) + y * np.cos(a)
    lines = ndimage.map_coordinates(grain, [(across * scale + shift * 97) % 512, (along * scale * .6 + shift * 211) % 512], order=1, mode="grid-wrap")
    return np.asarray(colour) * lines[..., None]


def smooth(low, high, v):
    t = np.clip((v - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def bead(v, low, high, height):
    """A half round moulding between two lines."""
    t = np.clip((v - low) / (high - low), 0, 1) * 2 - 1
    return height * np.sqrt(np.clip(1 - t * t, 0, 1))


def lit(height, colour, brass):
    """What these heights look like in the light: varnished wood, and brass where `brass` is 1."""
    size = len(height)
    gy, gx = np.gradient(ndimage.gaussian_filter(height, size / 700) * size / 2)
    normal = np.dstack([-gx, -gy, np.ones_like(gx)])
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    half = LIGHT + (0, 0, 1)
    half /= np.linalg.norm(half)
    facing, shine = np.clip(normal @ LIGHT, 0, 1), np.clip(normal @ half, 0, 1)
    varnished = colour * (.42 + .95 * facing)[..., None] + np.array([255, 236, 205]) * (.30 * shine ** 38)[..., None]
    sky = np.clip(.5 + .5 * np.sin(normal @ (-2.3, -3.4, 0) + .25), 0, 1)                            # brass shows light and dark around it
    metal = np.array([96, 62, 22]) + np.array([146, 122, 74]) * (sky ** 1.3)[..., None] + np.array([255, 244, 214]) * (.55 * shine ** 30)[..., None]
    return varnished * (1 - brass[..., None]) + metal * brass[..., None]


def save(name, colour, alpha, size):
    picture = Image.fromarray(np.dstack([np.clip(colour, 0, 255), np.clip(alpha, 0, 1) * 255]).round().astype(np.uint8), "RGBA")
    OUT.mkdir(parents=True, exist_ok=True)
    picture.resize((size, size), Image.LANCZOS, reducing_gap=3).save(OUT / name, quality=88, method=6)
    print(f"{name}: {(OUT / name).stat().st_size / 1024:.0f} KB")


def compass_case(size=384):
    x, y = field(size * FINE)
    r, turn = np.hypot(x, y), np.degrees(np.arctan2(y, x)) % 360
    stave = np.floor(((turn + 22.5) % 360) / 45).astype(int)
    colour = np.zeros((*r.shape, 3))
    for i in range(8):                                                                                  # eight pieces, each with its grain along the ring
        colour = np.where((stave == i)[..., None], wood(x, y, i * 45 + 90, TEAK, i + 1), colour)
    from_joint = np.abs((turn + 22.5) % 45 - 22.5) * -1 + 22.5
    colour *= (1 - .5 * np.exp(-(from_joint * np.pi / 180 * r / .006) ** 2))[..., None]
    height = .075 * smooth(CASE, .945, r) - .018 * np.exp(-((r - .925) / .009) ** 2) - .010 * np.exp(-((r - .838) / .007) ** 2)
    height += .03 * smooth(.925, .85, r) + bead(r, CARD, RIM, .03) * (r < RIM)
    brass = ((r < RIM) & (r > CARD)).astype(float)
    for a in np.radians((45, 135, 225, 315)):                                                           # a pin in every other piece
        d = np.hypot(x - .88 * np.cos(a), y - .88 * np.sin(a))
        height += np.where(d < .021, np.sqrt(np.clip(.021 ** 2 - d ** 2, 0, None)) * .8, 0)
        brass = np.maximum(brass, d < .021)
        colour *= (1 - .45 * np.exp(-(np.clip(d - .021, 0, None) / .010) ** 2))[..., None]
    mark = (y < -CARD + .055) & (y > -RIM) & (np.abs(x) < (-y - CARD + .055) * .75) & (r < RIM - .012)     # where the view looks
    height, brass = np.where(mark, .022 + .05 * (.055 - np.abs(x)), height), np.maximum(brass, mark)
    solid = np.maximum(smooth(CASE + .003, CASE - .003, r) * (r > CARD), mark)
    shade = np.hypot(x - .035, y - .05)                                                                 # the shadow of the rim on the card, and a gleam on the glass
    under = np.clip(smooth(CARD - .13, CARD + .04, shade) * .6 + .05, 0, 1) * (r <= CARD)
    under = np.maximum(under, .5 * ndimage.gaussian_filter(np.roll(mark.astype(float), (10, 8), (0, 1)), 5) * (r <= CARD))
    gleam = .13 * smooth(.66, .60, np.hypot(x, y)) * smooth(.64, .74, np.hypot(x - .16, y - .22)) * (r <= CARD)
    clear = np.maximum(under, gleam)
    glass = np.where((gleam > under)[..., None], (255, 250, 235), (22, 11, 5))
    save("compass-case.webp", np.where((solid > 0)[..., None], lit(height, colour, brass), glass), np.maximum(solid, clear * (solid == 0)), size)


def compass_card(size=384):
    x, y = field(size * FINE)
    r, n = np.hypot(x, y), size * FINE
    place = lambda angle, radius: ((np.sin(np.radians(angle)) * radius + 1) * n / 2, (1 - np.cos(np.radians(angle)) * radius) * n / 2)        # from the north, clockwise
    pieces, woods = Image.new("L", (n, n), 0), [(SATINWOOD, 12), (WALNUT, 0)]
    pen = ImageDraw.Draw(pieces)

    def inlay(shape, colour, turn):
        woods.append((colour, turn))
        pen.polygon(shape, fill=len(woods) - 1)

    ring = lambda radius, piece: pen.ellipse([(1 - radius) * n / 2, (1 - radius) * n / 2, (1 + radius) * n / 2, (1 + radius) * n / 2], fill=piece)
    ring(.99, 0)
    ring(LETTERS + .012, 1)
    ring(LETTERS, 0)
    for angle in range(0, 360, 15):
        if angle % 90:
            long, wide = (.10, 2.1) if angle % 45 == 0 else (.06, 1.1)
            inlay([place(angle - wide, CARD - .02), place(angle + wide, CARD - .02), place(angle + wide * .6, CARD - .02 - long), place(angle - wide * .6, CARD - .02 - long)], WALNUT, 90 + angle)
    for first, reach, waist in ((45, .37, .16), (0, .49, .145)):                                        # the small points lie under the large ones
        for angle in range(first, 360, 90):
            dark, light = (PADAUK, (226, 120, 84)) if angle == 0 else (WALNUT, MAPLE)
            inlay([place(angle, reach), place(angle - 45, waist), place(0, 0)], light, angle - 90 + 8)
            inlay([place(angle, reach), place(angle + 45, waist), place(0, 0)], dark, angle - 90 - 8)
    letter = ImageFont.truetype(str(FONT), int(.185 * n / 2))
    letter.set_variation_by_axes([700])
    for angle, name in zip(range(0, 360, 90), "NESW"):
        woods.append((PADAUK if name == "N" else WALNUT, 90))
        stamp = Image.new("L", (n, n), 0)
        left, top, right, bottom = letter.getbbox(name)
        ImageDraw.Draw(stamp).text((n / 2 - (left + right) / 2, place(0, (LETTERS + CARD) / 2)[1] - (top + bottom) / 2), name, font=letter, fill=255)
        pieces.paste(len(woods) - 1, mask=stamp.rotate(-angle).point(lambda v: 255 if v > 127 else 0))
    which, colour = np.asarray(pieces), np.zeros((n, n, 3))
    for i, (tone, turn) in enumerate(woods):
        here = which == i
        if here.any():
            colour[here] = wood(x[here][None], y[here][None], turn, tone, i)[0]
    joint = ndimage.gaussian_filter((ndimage.maximum_filter(which, 3) != ndimage.minimum_filter(which, 3)).astype(float), 1.1)
    colour *= (1 - .55 * np.clip(joint, 0, 1))[..., None]
    pin = np.hypot(x, y)
    height = np.where(pin < .05, np.sqrt(np.clip(.05 ** 2 - pin ** 2, 0, None)) * .8, 0)
    brass = (pin < .05).astype(float)
    colour *= (1 - .5 * np.exp(-(np.clip(pin - .05, 0, None) / .014) ** 2))[..., None]
    shown = np.where((brass > 0)[..., None], lit(height, colour, brass), colour * 1.02)
    save("compass-card.webp", shown, smooth(.80, .79, r), size)


def map_frame(size=640, wide=.135):
    """`wide` is the width of the wood; a line of brass runs inside it."""
    x, y = field(size * FINE)
    edge = 1 - np.maximum(np.abs(x), np.abs(y))                                                         # how far in from the outside
    sides = np.abs(x) > np.abs(y)
    colour = np.where(sides[..., None], wood(x, y, 90, TEAK, 3, 420), wood(x, y, 0, TEAK, 7, 420))
    colour *= (1 - .55 * np.exp(-((np.abs(x) - np.abs(y)) / .005) ** 2))[..., None]                     # the mitres
    line = wide + .018
    corner = .035
    out = np.hypot(np.clip(np.abs(x) - (1 - corner), 0, None), np.clip(np.abs(y) - (1 - corner), 0, None))
    height = .05 * smooth(0, .035, np.minimum(edge, corner - out)) - .012 * np.exp(-((edge - .045) / .007) ** 2) + .020 * smooth(.055, .10, edge) - .03 * smooth(.105, wide, edge)
    height += bead(edge, wide, line, .012)
    brass = ((edge > wide) & (edge < line)).astype(float)
    for a in (-1, 1):
        for b in (-1, 1):
            d = np.hypot(x - a * .925, y - b * .925)
            height += np.where(d < .019, np.sqrt(np.clip(.019 ** 2 - d ** 2, 0, None)) * .8, 0)
            brass = np.maximum(brass, d < .019)
            colour *= (1 - .45 * np.exp(-(np.clip(d - .019, 0, None) / .009) ** 2))[..., None]
    solid = (edge < line) * smooth(corner + .002, corner - .002, out)
    inner = np.minimum(x + 1, y + 1) - line                                                            # its shadow on the map falls to the right and down
    shadow = .5 * np.exp(-(np.clip(inner, 0, None) / .035) ** 2) * (edge >= line)
    save("map-frame.webp", np.where((edge < line)[..., None], lit(height, colour, brass), (18, 9, 4)), np.maximum(solid, shadow), size)


if __name__ == "__main__":
    compass_case()
    compass_card()
    map_frame()

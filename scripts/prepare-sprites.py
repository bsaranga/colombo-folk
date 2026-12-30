#!/usr/bin/env python3
"""Fit building pictures to the map: exact angle, true scale, clean edges.

in:   data/assets/sprites.json and the pictures it names
out:  web/wwwroot/sprites/<side>/<name>.webp and smaller <name>-<width>.webp,
      web/Data/sprites.json, which lists the pictures of each side

A picture is only right from one side of the map. "side" says which: starboard if left
out, or larboard. Pictures of the same building from both sides share one name.

For each picture, sprites.json gives three ground corners in pixels (left, front,
right) and the real length in metres of the wall between left and front. Generated
art can be a few degrees off, so the picture is stretched vertically until its
ground edges run at the angle the map needs. Stretching distorts walls, so a picture
that needs much of it is reported and should be redrawn over a guide
(draw-guides.py). "turn" is how many degrees the building is rotated
anticlockwise from facing due west (0 if left out).

Judge the frontage by the doors: they should come out 2 to 3 m tall.

Pictures painted over a guide from landmark-guides.py already have the right angle.
They give "scale" (pixels per metre) and "anchor" (the pixel that sits on the
landmark's position) instead, and are only cropped.

    prepare-sprites.py [name ...]       all pictures if no name is given

Requires Pillow.
"""
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from geo_transform import ACROSS, SIDES, UP

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "data" / "assets"
IMAGES = ROOT / "web" / "wwwroot" / "sprites"
MAX_PIXELS_PER_METRE = 32  # sharp at the closest zoom on a high-density screen
SMALLER = 256, 640         # widths of the extra copies, for when the map is zoomed out


def load(spec):
    image = Image.open(ASSETS / spec["file"]).convert("RGBA")
    # Drop the faint specks that background removal leaves behind.
    image.putalpha(image.getchannel("A").point(lambda a: 0 if a < 100 else a))
    box = image.getchannel("A").getbbox()
    return image.crop(box), box[0], box[1]


def side_of(spec):
    return spec.get("side", "starboard")


def save(image, spec):
    """Writes the picture and its smaller copies. Returns the widths, smallest first."""
    folder, name = IMAGES / side_of(spec), spec["name"]
    folder.mkdir(parents=True, exist_ok=True)
    image.save(folder / f"{name}.webp", quality=88, method=6)
    widths = [w for w in SMALLER if w < image.width * .8]
    for w in widths:
        small = image.resize((w, round(image.height * w / image.width)), Image.LANCZOS)
        small.save(folder / f"{name}-{w}.webp", quality=85, method=6)
    return [*widths, image.width]


def prepare_guided(spec):
    image, left, top = load(spec)
    widths = save(image, spec)
    metres = lambda pixels: round(pixels / spec["scale"], 3)
    return {
        "frontage": 0, "depth": 0, "turn": 0,       # no plot: placed by its anchor
        "width": metres(image.width), "height": metres(image.height),
        "frontX": metres(spec["anchor"][0] - left), "frontY": metres(spec["anchor"][1] - top),
        "widths": widths,
    }


def prepare(spec):
    if "anchor" in spec:
        return prepare_guided(spec)
    (lx, ly), (fx, fy), (rx, ry) = spec["left"], spec["front"], spec["right"]
    slopes = (fy - ly) / (fx - lx), (fy - ry) / (rx - fx)
    # How far one metre of each wall reaches across and up the screen.
    turn = math.radians(spec.get("turn", 0))
    plus, minus = math.cos(turn) + math.sin(turn), math.cos(turn) - math.sin(turn)
    across = plus * ACROSS, minus * ACROSS
    wanted = minus * UP / across[0], plus * UP / across[1]
    stretch = sum(wanted) / sum(slopes)
    off = max(abs(math.degrees(math.atan(s * stretch) - math.atan(w))) for s, w in zip(slopes, wanted))
    if off > 2 or not 0.87 < stretch < 1.15:
        print(f"warning: {spec['name']} does not fit the map's angle well ({off:.1f} deg off, stretch {stretch:.2f})")

    source_ppm = (fx - lx) / (spec["frontage"] * across[0])
    ppm = min(MAX_PIXELS_PER_METRE, source_ppm)   # never enlarge
    sx = ppm / source_ppm
    sy = sx * stretch

    image, left, top = load(spec)
    image = image.resize((round(image.width * sx), round(image.height * sy)), Image.LANCZOS)
    widths = save(image, spec)

    metres = lambda pixels: round(pixels / ppm, 3)
    return {
        "frontage": spec["frontage"],
        "depth": round((rx - fx) / source_ppm / across[1], 2),
        "turn": spec.get("turn", 0),
        "width": metres(image.width), "height": metres(image.height),
        "frontX": metres((fx - left) * sx), "frontY": metres((fy - top) * sy),
        "widths": widths,
    }


names = sys.argv[1:]
listing = ROOT / "web" / "Data" / "sprites.json"
specs = [s for s in json.loads((ASSETS / "sprites.json").read_text()) if not names or s["name"] in names]
sprites = json.loads(listing.read_text()) if names else {side: {} for side in SIDES}
with ThreadPoolExecutor(4) as pool:
    for spec, sprite in zip(specs, pool.map(prepare, specs)):
        sprites[side_of(spec)][spec["name"]] = sprite
        size = (IMAGES / side_of(spec) / f"{spec['name']}.webp").stat().st_size / 1024
        print(f"{side_of(spec)} {spec['name']}: {sprite['width']:.0f} x {sprite['height']:.0f} m picture, {size:.0f} KiB")
waiting = listing.with_suffix(".new")               # replaced in one step: the app may be reading it
waiting.write_text(json.dumps(sprites, indent=2) + "\n")
waiting.replace(listing)

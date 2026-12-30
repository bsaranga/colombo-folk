"""What every way of painting a slot has in common: reading it, drawing its template from the
map's exact camera angle, cutting a painting out, and putting it on the map.

Used by paint-slot.py (the local model) and asset-agent.py (OpenRouter).
"""
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

from chroma import background, untint
from geo_transform import SIDES, Frame
from solid import Model

ROOT = Path(__file__).resolve().parent.parent
SLOTS, ASSETS, DATA = ROOT / "data" / "slots", ROOT / "data" / "assets", ROOT / "web" / "Data"
IMAGES = ROOT / "web" / "wwwroot" / "sprites"

PIXELS = 700_000        # size of a painting; more is slower and hardly sharper on the map
HEADROOM = .22          # space above the block for spires, masts and treetops
GREEN, MAGENTA = ("#00b140", "bright green"), ("#e020d0", "bright magenta")

STYLE = ("Hand-painted illustration, fine dark ink outlines, soft watercolour texture, light weathering, warm light from the left. "
         "High three-quarter view from above, no perspective, no surrounding ground, no shadow outside it, isolated on a flat solid {} background.")


def backdrop(words):
    """The background's colour and its name: one that the picture itself will not have."""
    return GREEN if re.search(r"pink|purple|magenta|violet|lotus|bougainvillea", words, re.I) else MAGENTA


def is_slug(text):
    return re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", text) and (SLOTS / f"{text}.md").exists()


def read_slot(slug):
    head, prompt = re.fullmatch(r"---\n(.*?)\n---\n(.*)", (SLOTS / f"{slug}.md").read_text(), re.S).groups()
    slot = dict(line.split(": ", 1) for line in head.splitlines())
    slot["corners"] = [tuple(map(float, c.split())) for c in slot["corners"].split(", ")]
    prompt, _, back = " ".join(prompt.split()).partition("Back:")
    return {**slot, "height": float(slot["height"]), "prompt": prompt.strip().rstrip("."), "back": back.strip().rstrip(".")}


def write_json(path, value):
    """In one step, because the app may be reading the file."""
    waiting = path.with_suffix(".new")
    waiting.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    waiting.replace(path)


def faces_starboard(corners):
    """Whether the first side of the outline, which is the front, is seen from the coast."""
    (e0, n0), (e1, n1) = corners[:2]
    out_e, out_n = n1 - n0, e0 - e1                     # to the right of the direction of drawing
    if not Polygon(corners).exterior.is_ccw:
        out_e, out_n = -out_e, -out_n
    return out_e + out_n < 0


def describe_view(corners, side):
    """What the template shows, in words. Without it the model likes to turn a building to
    show its corner, most of all when one wall nearly faces the viewer."""
    ccw = 1 if Polygon(corners).exterior.is_ccw else -1
    walls = []
    for (e0, n0), (e1, n1) in zip(corners, [*corners[1:], corners[0]]):
        walls.append((ccw * (n1 - n0), ccw * (e0 - e1), (e0 - n0 + e1 - n1) / 2))      # outward, and place across the screen
    front, seen = math.atan2(walls[0][1], walls[0][0]), {}
    for out_e, out_n, x in walls:
        if SIDES[side] * (out_e + out_n) >= 0:
            continue                                                                    # faces away
        away = abs(math.degrees((math.atan2(out_n, out_e) - front + math.pi) % math.tau - math.pi))
        name = "front wall" if away < 45 else "back wall" if away > 135 else "side wall"
        width = abs(out_e + out_n)                                                  # on the screen
        total, middle = seen.get(name, (0, 0))
        seen[name] = total + width, middle + width * x * SIDES[side]
    (name, (width, _)), *others = sorted(seen.items(), key=lambda wall: -wall[1][0])
    if width > .75 * sum(w for w, _ in seen.values()):
        return (f"We look down from above and almost straight at the {name}, whose bottom edge is nearly horizontal across the picture. "
                "The other walls recede straight up the picture and are almost hidden. Do not turn the building to show its corner.")
    left, right = sorted([name, others[0][0]], key=lambda n: seen[n][1] / seen[n][0])
    return f"We see its {left} on the left and its {right} on the right."


def draw_template(shape, height, side, colour):
    """Returns the picture, pixels per metre and the pixel where the slot's middle stands."""
    model = Model(180 if side == "larboard" else 0)
    model.prism(shape, 0, height, "#d9d4c8", "#efeae0")
    block, (width, tall), scale, (x, y) = model.draw(colour, pixels=PIXELS)
    extra = 16 * round(tall * HEADROOM / 16)
    picture = Image.new("RGB", (width, tall + extra), colour)
    picture.paste(block, (0, extra))
    return picture, scale, [x, round(y + extra, 1)]


def lay_out(slot):
    """The slot in metres around its middle: corners as drawn, the shape, and the middle's (lat, lon)."""
    world = json.loads((DATA / "world.json").read_text())
    frame = Frame(world["originE"], world["originN"])
    corners = [frame.ground(lon, lat) for lat, lon in slot["corners"]]
    middle = Polygon(corners).centroid
    corners = [(e - middle.x, n - middle.y) for e, n in corners]
    return corners, orient(Polygon(corners)), frame.wgs84(middle.x, middle.y)


def fit(alpha, template, colour, scale, anchor):
    """The model often paints a little smaller than the template. Compares how wide both are
    and where they touch the ground, and returns the painting's own scale and anchor."""
    block = np.abs(np.asarray(template).astype(int) - colour).sum(-1) > 60

    def extent(mask):
        rows, columns = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
        return columns[0], columns[-1], rows[-1]

    (left, right, bottom), (own_left, own_right, own_bottom) = extent(block), extent(alpha > .5)
    ratio = min(max((own_right - own_left) / (right - left), .8), 1.2)
    middle, own_middle = (left + right) / 2, (own_left + own_right) / 2
    x, y = own_middle + (anchor[0] - middle) * ratio, own_bottom - (bottom - anchor[1]) * ratio
    return round(scale * ratio, 4), [round(float(x), 1), round(float(y), 1)]


def cut_out(painting, colour, target):
    """Takes the painting off its background. Returns how solid each pixel is. Unlike
    cut-out.py this does not hold the painting to its template: a spire or a tree may well
    reach outside a plain block."""
    rgb = np.asarray(Image.open(painting).convert("RGB"))
    colour = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
    key = [i for i in range(3) if colour[i] > 128]
    rest = [i for i in range(3) if i not in key]
    tint = rgb[..., key].min(-1).astype(int) - rgb[..., rest].max(-1)
    ground, key, rest = background(rgb, colour, ndimage.binary_erosion(tint > 90, iterations=3))
    alpha = 1 - ground
    # What is not joined to the background is part of the picture, unless it has its colour.
    labels, _ = ndimage.label(alpha < .5)
    border = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    alpha[(labels > 0) & ~np.isin(labels, border) & (tint < 60)] = 1
    labels, count = ndimage.label(alpha > .3)
    if not count:
        sys.exit("The image model painted nothing in the slot. Try another prompt.")
    sizes = ndimage.sum_labels(np.ones_like(labels), labels, range(1, count + 1))
    alpha[np.isin(labels, [i for i, size in enumerate(sizes, 1) if size < max(sizes) * .01])] = 0      # specks
    rgba = np.dstack([untint(rgb, alpha, key, rest), alpha * 255]).round().astype(np.uint8)
    Image.fromarray(rgba, "RGBA").save(target, quality=95, method=6)
    return alpha


def place(slug, slot, shape, middle, colour, views):
    """Puts finished paintings on the map. views: (side, scale, anchor) of each template in
    the work folder. Nothing on the map changes before this."""
    print("step: Putting it on the map", flush=True)
    work, entries = SLOTS / "work" / slug, []
    for side, scale, anchor in views:
        file = f"{slug}.webp" if side == "starboard" else f"{slug}-larboard.webp"
        alpha = cut_out(work / f"{side}-painting.png", colour, ASSETS / file)
        template = Image.open(work / f"{side}-template.png").convert("RGB")
        scale, anchor = fit(alpha, template, [int(colour[i:i + 2], 16) for i in (1, 3, 5)], scale, anchor)
        entries.append({"name": slug, "side": side, "file": file, "scale": scale, "anchor": anchor})
    listing = ASSETS / "sprites.json"
    write_json(listing, [*(s for s in json.loads(listing.read_text()) if s["name"] != slug), *entries])
    subprocess.run([sys.executable, str(ROOT / "scripts" / "prepare-sprites.py"), slug], check=True)
    buildings = [b for b in json.loads((DATA / "buildings.json").read_text()) if b["slug"] != slug]
    buildings.append({"slug": slug, "name": slot["name"], "about": slot["about"], "lat": round(middle[0], 7), "lon": round(middle[1], 7),
                      "sprite": slug, "landmark": slot["kind"] == "landmark", "height": slot["height"],
                      "plot": [[round(e, 2), round(n, 2)] for e, n in shape.exterior.coords[:-1]]})
    write_json(DATA / "buildings.json", buildings)


def remove(slug):
    write_json(DATA / "buildings.json", [b for b in json.loads((DATA / "buildings.json").read_text()) if b["slug"] != slug])
    sprites = json.loads((DATA / "sprites.json").read_text())
    write_json(DATA / "sprites.json", {side: {n: s for n, s in all_.items() if n != slug} for side, all_ in sprites.items()})
    specs = json.loads((ASSETS / "sprites.json").read_text())
    for spec in (s for s in specs if s["name"] == slug):
        (ASSETS / spec["file"]).unlink(missing_ok=True)
    write_json(ASSETS / "sprites.json", [s for s in specs if s["name"] != slug])
    for side in SIDES:
        for file in [IMAGES / side / f"{slug}.webp", *(IMAGES / side / f"{slug}-{w}.webp" for w in (256, 640))]:
            file.unlink(missing_ok=True)
    shutil.rmtree(SLOTS / "work" / slug, ignore_errors=True)

#!/usr/bin/env python3
"""Remove the flat background from the painted landmarks and list them as sprites.

in:   <folder>/<name>.png (from paint-guides.py), data/assets/guides/
out:  data/assets/<name>.webp, entries in data/assets/sprites.json

The guide says where the building is, so a wrong colour inside it is never removed and
a stray mark well outside it always is. Prints how far the painted outline strays from
the guide. Requires Pillow, numpy and scipy.

    cut-out.py <folder> [name ...]
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ASSETS = Path(__file__).resolve().parent.parent / "data" / "assets"
MARGIN = 12     # pixels the painting may stray outside the guide

guides = json.loads((ASSETS / "guides" / "guides.json").read_text())
listing = ASSETS / "sprites.json"
sprites = {s["name"]: s for s in json.loads(listing.read_text())}


def background(rgb, colour, outside):
    """0 where the pixel is clearly building, 1 where it is clearly background. The model
    repaints the background a little, so each pixel is compared with what was painted
    outside the building nearby."""
    rgb = rgb.astype(float)
    key = [i for i in range(3) if colour[i] > 128]
    rest = [i for i in range(3) if i not in key]
    weight = ndimage.gaussian_filter(outside.astype(float), 12) + 1e-6
    local = np.dstack([ndimage.gaussian_filter(rgb[..., i] * outside, 12) / weight for i in range(3)])
    excess = lambda c: c[..., key].min(-1) - c[..., rest].max(-1)
    typical = np.median(excess(rgb)[outside])
    tint = np.clip((excess(rgb) / typical - .2) / .45, 0, 1)            # still strongly tinted
    same = np.clip(1.6 - np.linalg.norm(rgb - local, axis=-1) / 32, 0, 1)   # or like its surroundings
    return np.maximum(tint, np.where(weight > .001, same, 0)), key, rest


for name in sys.argv[2:] or [n for n in guides if (Path(sys.argv[1]) / f"{n}.png").exists()]:
    colour = [int(guides[name]["background"][i:i + 2], 16) for i in (1, 3, 5)]
    guide = np.asarray(Image.open(ASSETS / "guides" / f"{name}.png").convert("RGB"))
    paint = np.asarray(Image.open(Path(sys.argv[1]) / f"{name}.png").convert("RGB"))
    inside = np.abs(guide.astype(int) - colour).sum(-1) > 60
    to_guide = ndimage.distance_transform_edt(~inside)
    depth = ndimage.distance_transform_edt(inside)

    ground, key, rest = background(paint, colour, to_guide > MARGIN)
    alpha = 1 - ground
    solid = alpha > .5
    outline = solid ^ ndimage.binary_erosion(solid)
    near = outline & (to_guide < 40)
    stray = np.percentile((to_guide + np.maximum(depth - 1, 0))[near], [50, 95])

    alpha[depth > MARGIN] = 1
    alpha[to_guide > MARGIN] = 0
    labels, count = ndimage.label(alpha > .3)
    if count > 1:                                   # drop specks, keep separate masts
        sizes = ndimage.sum_labels(np.ones_like(labels), labels, range(1, count + 1))
        for i, size in enumerate(sizes, 1):
            if size < 400:
                alpha[labels == i] = 0
    # Take the key colour's tint off the edge.
    out = paint.astype(float)
    edge = ndimage.binary_dilation(alpha < .98, iterations=4)
    limit = out[..., rest].max(-1)
    for channel in key:
        out[..., channel] = np.where(edge, np.minimum(out[..., channel], limit), out[..., channel])
    rgba = np.dstack([out, alpha * 255]).round().astype(np.uint8)
    Image.fromarray(rgba, "RGBA").save(ASSETS / f"{name}.webp", quality=95, method=6)
    sprites[name] = {"name": name, "file": f"{name}.webp", "scale": guides[name]["scale"], "anchor": guides[name]["anchor"]}
    print(f"{name}: outline within {stray[0]:.0f} px of the guide, 95% within {stray[1]:.0f} px")

listing.write_text(json.dumps(list(sprites.values()), indent=2) + "\n")

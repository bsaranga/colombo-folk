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

from chroma import background, untint

ASSETS = Path(__file__).resolve().parent.parent / "data" / "assets"
MARGIN = 12     # pixels the painting may stray outside the guide

guides = json.loads((ASSETS / "guides" / "guides.json").read_text())
listing = ASSETS / "sprites.json"
sprites = {(s["name"], s.get("side")): s for s in json.loads(listing.read_text())}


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
    out = untint(paint, alpha, key, rest)
    rgba = np.dstack([out, alpha * 255]).round().astype(np.uint8)
    Image.fromarray(rgba, "RGBA").save(ASSETS / f"{name}.webp", quality=95, method=6)
    sprites[name, None] = {"name": name, "file": f"{name}.webp", "scale": guides[name]["scale"], "anchor": guides[name]["anchor"]}
    print(f"{name}: outline within {stray[0]:.0f} px of the guide, 95% within {stray[1]:.0f} px")

listing.write_text(json.dumps(list(sprites.values()), indent=2) + "\n")

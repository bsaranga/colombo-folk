#!/usr/bin/env python3
"""The bare ground's height in and around the region, without the houses and trees that satellites see on it.

in:   two tiles of the Copernicus 30 m elevation model, downloaded to data/relief/ when missing (6 MB)
out:  data/region/relief.png   16 bits grey: centimetres above the sea, a pixel for every STEP metres,
                               north at the top, the map origin in the middle

    python3 scripts/extract-relief.py

Copernicus data is free to use with this credit: "Produced using Copernicus WorldDEM-30 (c) DLR e.V. 2010-2014
and (c) Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA".
"""
import importlib
import sys
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
TILES, OUT = ROOT / "data" / "relief", ROOT / "data" / "region" / "relief.png"
URL = "https://copernicus-dem-30m.s3.amazonaws.com/{0}/{0}.tif"
HALF, STEP = 13000, 50                     # metres
sys.path.insert(0, str(ROOT / "scripts"))
from geo_transform import utm44_to_wgs84  # noqa: E402


def tile(lat):
    name = f"Copernicus_DSM_COG_10_N{lat:02}_00_E079_00_DEM"
    path = TILES / f"{name}.tif"
    if not path.exists():
        TILES.mkdir(parents=True, exist_ok=True)
        path.write_bytes(urllib.request.urlopen(URL.format(name), timeout=120).read())
    Image.MAX_IMAGE_PIXELS = None
    return np.asarray(Image.open(path), float)


def main():
    frame, _, _ = importlib.import_module("generate-map").survey()
    seen = np.vstack([tile(7), tile(6)])                                       # 6 to 8 degrees north, a pixel a second of arc
    fine, u = 25, np.arange(-HALF, HALF + 1, 25.) / HALF / 2 + .5
    east, north = np.meshgrid(u, u[::-1])
    corner = {(i, j): utm44_to_wgs84(frame.origin_e + (2 * i - 1) * HALF, frame.origin_n + (2 * j - 1) * HALF) for i in (0, 1) for j in (0, 1)}
    lat, lon = (sum(c[k] * (east if i else 1 - east) * (north if j else 1 - north) for (i, j), c in corner.items()) for k in (0, 1))
    top = ndimage.map_coordinates(seen, [(8 - lat) * 3600 - .5, (lon - 79) * 3600 - .5], order=1, mode="nearest")
    # Streets and gardens are the lowest things around; houses stand out above them.
    ground = ndimage.gaussian_filter(ndimage.percentile_filter(top, 15, size=225 // fine), 75 / fine)[::STEP // fine, ::STEP // fine]
    Image.fromarray((np.clip(ground, 0, 600) * 100).round().astype(np.uint16)).save(OUT)
    print(f"{OUT.relative_to(ROOT)}: {ground.shape[0]} x {ground.shape[1]}, up to {ground.max():.0f} m, {OUT.stat().st_size / 1e3:.0f} KB")


if __name__ == "__main__":
    main()

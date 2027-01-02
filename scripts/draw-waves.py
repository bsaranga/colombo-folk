#!/usr/bin/env python3
"""Small waves and foam for the water of the city, as one picture that repeats without a seam.

out:  3d-experiments/viewer/library/waves.avif   red and green: how much the water leans to the east and north, STEEP for white
                                                 blue: foam. What is brighter than 1 - a is foam, where a share `a` of the water is white

    python3 scripts/draw-waves.py

The waves are those that a light wind makes: many at once, most of them running with it, the long ones higher than the short ones."""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

OUT = Path(__file__).resolve().parent.parent / "3d-experiments/viewer/library/waves.avif"
SIZE, ACROSS = 512, 90.                                   # pixels, and metres that they cover
STEEP = 4.                                                # times the usual lean, for white: what lies beyond is cut off
LONGEST, SHORTEST = 17., .8                               # metres from crest to crest


def waves(dice):
    k = np.fft.fftfreq(SIZE, 1 / SIZE) * 2 * np.pi / ACROSS
    kx, ky = np.meshgrid(k, k)
    size = np.hypot(kx, ky)
    size[0, 0] = 1
    ahead = kx / size                                                                 # the wind blows to the east here; the shader turns the picture
    spectrum = size ** -4. * np.exp(-(2 * np.pi / LONGEST / size) ** 2) * np.exp(-(size * SHORTEST / 2 / np.pi) ** 2) * (.15 + np.abs(ahead) ** 3) * np.where(ahead < 0, .35, 1)
    spectrum[0, 0] = 0
    noise = np.fft.fft2(dice.normal(size=(SIZE, SIZE)))
    field = noise * np.sqrt(spectrum)
    x, y = (np.fft.ifft2(field * 1j * part).real for part in (kx, ky))
    push = [np.fft.ifft2(field * 1j * part / size).real for part in (kx, ky)]         # water gathers at the crests: that makes them sharp
    push = [p / np.hypot(*push).std() * .55 for p in push]
    row, column = np.mgrid[:SIZE, :SIZE]
    at = [row + push[1] * SIZE / ACROSS, column + push[0] * SIZE / ACROSS]
    x, y = (ndimage.map_coordinates(v, at, order=1, mode="grid-wrap") for v in (x, y))
    usual = np.sqrt((x ** 2 + y ** 2).mean() / 2)
    return -x / usual, -y / usual


def cells(dice, count, bend):
    """Foam: thin walls round holes of many sizes. 1 on the walls."""
    points = (np.stack(np.meshgrid(np.arange(count), np.arange(count)), -1) + dice.uniform(.05, .95, (count, count, 2))).reshape(-1, 2) / count * SIZE
    all_of = np.concatenate([points + (i * SIZE, j * SIZE) for i in (-1, 0, 1) for j in (-1, 0, 1)])
    from scipy.spatial import cKDTree
    row, column = np.mgrid[:SIZE, :SIZE].astype(float)
    far, _ = cKDTree(all_of).query(np.stack([(column + bend[0]) % SIZE, (row + bend[1]) % SIZE], -1).reshape(-1, 2), k=2)
    wall = (far[:, 1] - far[:, 0]).reshape(SIZE, SIZE) / (SIZE / count)
    return np.exp(-wall * 5.5)


def cloud(dice, pixels):
    v = ndimage.gaussian_filter(dice.normal(size=(SIZE, SIZE)), pixels, mode="wrap")
    return v / v.std()


def foam(dice):
    bend = [cloud(dice, 14) * 9 + cloud(dice, 5) * 3 for _ in range(2)]
    v = cells(dice, 15, bend) + .75 * cells(dice, 34, bend) + .45 * cells(dice, 80, bend) + .32 * cloud(dice, 26) + .10 * cloud(dice, 2)
    order = np.empty(v.size)
    order[np.argsort(v, axis=None)] = np.linspace(0, 1, v.size)                       # every brightness as common as any other
    return order.reshape(v.shape)


if __name__ == "__main__":
    dice = np.random.default_rng(3)
    x, y = waves(dice)
    lean = lambda v: np.clip(v / STEEP * .5 + .5, 0, 1)
    picture = np.dstack([lean(x), lean(y), foam(dice)])
    Image.fromarray((picture[::-1] * 255).round().astype(np.uint8)).save(OUT, quality=80, subsampling="4:4:4", speed=4)
    back = np.asarray(Image.open(OUT).convert("RGB")) / 255.
    print(f"{OUT.name}: {OUT.stat().st_size / 1024:.0f} KB, off by {np.abs(back - picture[::-1]).mean((0, 1)).round(3)}")

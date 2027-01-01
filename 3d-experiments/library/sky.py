#!/usr/bin/env python3
"""The sky that lights the game: a CC0 photograph, https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky

    python3 sky.py

It is turned so that its sun stands where the game's sun is, and the sun itself is taken out, because
the game has its own, which casts shadows. The lower half becomes sunlit ground, so that light also
comes from below.   out: ../viewer/library/sky.hdr
"""
import math
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

PHOTO = "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/kloofendal_48d_partly_cloudy_puresky_1k.hdr"
OUT = Path(__file__).resolve().parent.parent / "viewer" / "library" / "sky.hdr"
SUN = (-.42, .52, .80)                                    # as in viewer/scene.js: right, up, towards the viewer
WIDE, HIGH = 512, 256
BRIGHTEST = 6.0                                           # clouds stay, the sun goes
GROUND, LEVEL = np.array([.30, .24, .16]), .46             # colour of the ground; average brightness of the sky


def read(data):
    """A Radiance .hdr file with run-length coding, as rows x columns x 3."""
    head, _, rest = data.partition(b"\n\n")
    size, _, rest = rest.partition(b"\n")
    high, wide = int(size.split()[1]), int(size.split()[3])
    out, at = np.zeros((high, 4, wide), np.uint8), 0
    for y in range(high):
        at += 4
        for channel in range(4):
            x = 0
            while x < wide:
                n = rest[at]
                if n > 128:
                    out[y, channel, x:x + n - 128] = rest[at + 1]
                    x, at = x + n - 128, at + 2
                else:
                    out[y, channel, x:x + n] = np.frombuffer(rest, np.uint8, n, at + 1)
                    x, at = x + n, at + 1 + n
    return out[:, :3].transpose(0, 2, 1) * np.exp2(out[:, 3].astype(np.float32) - 136)[..., None]


def write(path, light):
    top = np.maximum(light.max(-1), 1e-9)
    power = np.ceil(np.log2(top * 256 / 255.5))
    data = np.dstack([np.clip(light / np.exp2(power - 8)[..., None] + .5, 0, 255), power + 128]).astype(np.uint8)
    rows = [b"\2\2" + bytes([WIDE >> 8, WIDE & 255]) + b"".join(bytes([len(part)]) + part.tobytes() for c in range(4) for part in np.split(row[:, c], range(128, WIDE, 128))) for row in data]
    path.write_bytes(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y %d +X %d\n" % (HIGH, WIDE) + b"".join(rows))


request = urllib.request.Request(PHOTO, headers={"User-Agent": "texture-library-script/1.0"})
photo = read(urllib.request.urlopen(request, timeout=120).read())
row, column = np.unravel_index(photo.sum(-1).argmax(), photo.shape[:2])
# three.js looks up a direction at u = atan2(z, x) / 2 pi + 1/2.
wanted = math.atan2(SUN[2], SUN[0]) / math.tau + .5
photo = np.roll(photo, round(wanted * photo.shape[1]) - column, 1)
print(f"sun was {90 - row / photo.shape[0] * 180:.0f} degrees high, the game's is {math.degrees(math.asin(SUN[1] / math.hypot(*SUN))):.0f}")
light = np.dstack([np.asarray(Image.fromarray(np.minimum(photo[..., i], BRIGHTEST * np.median(photo))).resize((WIDE, HIGH), Image.BOX)) for i in range(3)])
up = np.sin(np.pi / 2 - (np.arange(HIGH) + .5) / HIGH * np.pi)                     # height of each row: 1 above, -1 below
sky = up > 0
weight = np.cos(np.arcsin(up[sky]))[:, None, None]
light *= LEVEL / ((light[sky].mean(-1, keepdims=True) * weight).sum() / weight.sum() / WIDE)
haze = light[sky][-6:].mean((0, 1))
light[~sky] = GROUND + (haze - GROUND) * np.clip(1 + up[~sky] * 9, 0, 1)[:, None, None]
write(OUT, light.astype(np.float32))
print(f"{OUT.name}: {OUT.stat().st_size // 1024} KiB, sky {light[sky].mean((0, 1)).round(2)}, ground {light[-1, 0].round(2)}")

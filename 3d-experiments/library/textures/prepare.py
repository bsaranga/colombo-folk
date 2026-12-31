#!/usr/bin/env python3
"""Fetch the CC0 textures in textures.json and bring them into one form.

    python3 prepare.py            only what is missing
    python3 prepare.py brick      these again

out:  ready/<name>_{base,normal,orm}.png       1024 px, for baking in Blender (not in git)
      ../../viewer/library/<name>_*.webp       512 px, for the browser

"neutral" removes the colour and sets the brightness, so that a building can tint it.
"tint" keeps the texture's variation and moves its average to this colour.
"""
import io
import json
import sys
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

HERE = Path(__file__).resolve().parent
SOURCE, READY, WEB = HERE / "source", HERE / "ready", HERE.parent.parent / "viewer" / "library"
PX, WEB_PX = 1024, 512


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "texture-library-script/1.0"})
    return urllib.request.urlopen(request, timeout=120).read()


def download(origin):
    """The original files of one texture, as {map name: path}."""
    site, asset = origin.split(":")
    folder = SOURCE / asset
    if not folder.exists():
        files = {}
        if site == "polyhaven":
            listing = json.loads(fetch(f"https://api.polyhaven.com/files/{asset}"))
            for ours, theirs in (("color", "Diffuse"), ("normal", "nor_gl"), ("arm", "arm")):
                files[ours] = fetch(listing[theirs]["1k"]["jpg"]["url"])
        else:
            pack = zipfile.ZipFile(io.BytesIO(fetch(f"https://ambientcg.com/get?file={asset}_1K-JPG.zip")))
            names = {"Color": "color", "NormalGL": "normal", "Roughness": "roughness", "AmbientOcclusion": "ao", "Opacity": "opacity"}
            for entry in pack.namelist():
                kind = names.get(Path(entry).stem.split("_")[-1])
                if kind:
                    files[kind] = pack.read(entry)
        folder.mkdir(parents=True)
        for kind, data in files.items():
            (folder / f"{kind}.jpg").write_bytes(data)
    return {p.stem: p for p in folder.glob("*.jpg")}


def pixels(path, mode="RGB"):
    return np.asarray(Image.open(path).convert(mode).resize((PX, PX), Image.LANCZOS), np.float32) / 255


def linear(c):
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def srgb(c):
    return np.where(c <= .0031308, c * 12.92, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - .055)


def cut_joints(base, normal, orm, across, courses, width, size):
    """V-shaped grooves between blocks laid in running bond. `width` in metres."""
    v, u = np.mgrid[0:PX, 0:PX] / PX
    row = np.floor(v * courses)
    half = width / 2
    def gap(t, count):                                    # signed distance to the nearest joint, in metres
        t = t * count
        return (t - np.round(t)) * size / count
    dv, du = gap(v, courses), gap(u + (row % 2) / 2 / across, across)
    lean = .75
    for axis, d, sign in ((0, du, 1), (1, dv, -1)):
        inside = np.abs(d) < half
        normal[..., axis] = np.where(inside, np.clip(.5 - sign * np.sign(d) * lean / 2, 0, 1), normal[..., axis])
    joint = np.minimum(np.abs(du), np.abs(dv))
    normal[..., 2] = np.where(joint < half, .5 + .5 * np.sqrt(1 - lean ** 2), normal[..., 2])
    shade = np.clip(joint / half, 0, 1)
    base[..., :3] *= (.62 + .38 * shade)[..., None]
    orm[..., 0] *= .5 + .5 * shade


def fallen(base, normal, orm):
    """Four ragged holes in plaster, one to a quarter of the picture, with this material showing in them."""
    dice, half = np.random.default_rng(7), PX // 2
    v, u = np.mgrid[0:half, 0:half] / half * 2 - 1
    alpha, lip = np.zeros((PX, PX), np.float32), np.zeros((PX, PX), np.float32)
    for i, (wide, high) in enumerate(((.8, .62), (.6, .8), (.82, .45), (.7, .7))):
        rough = sum(a * n / n.std() for a, n in ((a, gaussian_filter(dice.normal(size=(half, half)), s)) for a, s in ((.13, 50), (.06, 16), (.02, 4))))
        depth = 1 - np.hypot(u / wide, v / high) + rough                               # above 0: the plaster is gone
        spot = np.s_[i // 2 * half:i // 2 * half + half, i % 2 * half:i % 2 * half + half]
        rim = np.clip((1 - np.maximum(np.abs(u), np.abs(v))) * 12, 0, 1)
        alpha[spot], lip[spot] = np.clip(depth * 28 + 1, 0, 1) * rim, np.clip(depth * 18, 0, 1)
    down, across = np.gradient(gaussian_filter(lip, 1.5))
    lean = lambda channel, slope: np.clip(channel + slope * 9 * (lip < .98), 0, 1)
    normal[..., 0], normal[..., 1] = lean(normal[..., 0], across), lean(normal[..., 1], -down)
    shade = np.clip(np.roll(lip, 7, 0), 0, 1)                                          # the upper edge casts a shadow
    edge = (1 - lip)[..., None]
    base[:] = base * (1 - edge) + np.float32([.72, .68, .60]) * edge
    base *= (.5 + .5 * np.minimum(shade, 1))[..., None]
    orm[..., 0] *= .5 + .5 * shade
    return np.dstack([base, alpha])


def prepare(name, how):
    maps = download(how["from"])
    colour = linear(pixels(maps["color"]))
    if "soften" in how:                                   # less contrast between one tile and the next
        colour += (colour.mean((0, 1)) - colour) * how["soften"]
    if "neutral" in how:
        grey = colour.mean(-1, keepdims=True)
        colour = np.repeat(grey / grey.mean() * linear(np.float32(how["neutral"])), 3, -1)
    elif "tint" in how:
        target = linear(np.array([int(how["tint"][i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32))
        colour = colour * target / colour.mean((0, 1))
    base = srgb(np.clip(colour, 0, 1))
    if how.get("alpha"):
        base = np.dstack([base, pixels(maps["opacity"], "L")])
    if "arm" in maps:
        orm = pixels(maps["arm"])
        orm[..., 2] = 0
    else:
        ao = pixels(maps["ao"], "L") if "ao" in maps else np.ones((PX, PX), np.float32)
        orm = np.dstack([ao, pixels(maps["roughness"], "L"), np.zeros((PX, PX), np.float32)])
    normal = pixels(maps["normal"])
    if "joints" in how:
        cut_joints(base, normal, orm, *how["joints"], how["size"])
    if how.get("fallen"):
        base = fallen(base, normal, orm)
    for kind, data in (("base", base), ("normal", normal), ("orm", orm)):
        image = Image.fromarray((np.clip(data, 0, 1) * 255 + .5).astype(np.uint8))
        image.save(READY / f"{name}_{kind}.png")
        if not how.get("baked"):
            image.resize((WEB_PX, WEB_PX), Image.LANCZOS).save(WEB / f"{name}_{kind}.webp", quality=88 if kind == "normal" else 80, method=6)
    return name


if __name__ == "__main__":
    library = json.loads((HERE / "textures.json").read_text())
    for folder in (SOURCE, READY, WEB):
        folder.mkdir(parents=True, exist_ok=True)
    wanted = sys.argv[1:] or [n for n in library if not (READY / f"{n}_orm.png").exists() or not (library[n].get("baked") or (WEB / f"{n}_orm.webp").exists())]
    with ThreadPoolExecutor(4) as pool:
        for done in pool.map(lambda n: prepare(n, library[n]), wanted):
            print(done)

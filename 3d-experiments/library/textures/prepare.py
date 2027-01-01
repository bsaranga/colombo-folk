#!/usr/bin/env python3
"""Fetch the CC0 textures in textures.json and bring them into one form.

    python3 prepare.py            only what is missing
    python3 prepare.py brick      these again

out:  ready/<name>_{base,normal,orm}.png       1024 px, for baking in Blender (not in git)
      ../../viewer/library/<name>_*            512 px, for the browser: colour and orm as .webp, normals as
                                               .avif, because .webp halves their resolution
      ../../viewer/library/materials.json      what the browser needs to know about them

"orm" holds occlusion, roughness and metal in red, green and blue. No surface here is metal, so blue is 0.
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
    if not (folder / "height.jpg").exists():
        files = {}
        if site == "polyhaven":
            listing = json.loads(fetch(f"https://api.polyhaven.com/files/{asset}"))
            for ours, theirs in (("color", "Diffuse"), ("normal", "nor_gl"), ("arm", "arm"), ("height", "Displacement")):
                files[ours] = fetch(listing[theirs]["1k"]["jpg"]["url"])
        else:
            pack = zipfile.ZipFile(io.BytesIO(fetch(f"https://ambientcg.com/get?file={asset}_1K-JPG.zip")))
            names = {"Color": "color", "NormalGL": "normal", "Roughness": "roughness", "AmbientOcclusion": "ao", "Opacity": "opacity", "Displacement": "height"}
            for entry in pack.namelist():
                kind = names.get(Path(entry).stem.split("_")[-1])
                if kind:
                    files[kind] = pack.read(entry)
        folder.mkdir(parents=True, exist_ok=True)
        for kind, data in files.items():
            (folder / f"{kind}.jpg").write_bytes(data)
    return {p.stem: p for p in folder.glob("*.jpg")}


def pixels(path, mode="RGB"):
    return np.asarray(Image.open(path).convert(mode).resize((PX, PX), Image.LANCZOS), np.float32) / 255


def linear(c):
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def srgb(c):
    return np.where(c <= .0031308, c * 12.92, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - .055)


def slopes(normal):
    """How steeply the surface rises to the right and upwards: unlike normals, slopes can be added and scaled."""
    n = normal * 2 - 1
    return n[..., :2] / np.maximum(n[..., 2:], .08)


def upright(slope):
    n = np.dstack([slope, np.ones(slope.shape[:2], np.float32)])
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * .5 + .5


def blur(a, px):
    return gaussian_filter(a, (px, px, 0)[:a.ndim], mode="wrap")


def occlusion(height):
    """Shade in what lies lower than its surroundings, near and far."""
    shade, spread = np.ones_like(height), height.std() + 1e-6
    for px in (2, 5, 14):
        shade *= 1 - .15 * np.clip((blur(height, px) - height) / spread, 0, 3)
    return shade


def shrink(normal):
    """To browser size, as steep on average as before: plain averaging would flatten it."""
    full = slopes(normal)
    small = np.dstack([np.asarray(Image.fromarray(full[..., i]).resize((WEB_PX, WEB_PX), Image.BOX)) for i in (0, 1)])
    return upright(small * min(1.8, full.std() / small.std()))


def cut_joints(base, normal, orm, across, courses, width, shift, size):
    """V-shaped grooves between blocks. `width` in metres; each course is moved by `shift` of a block."""
    v, u = np.mgrid[0:PX, 0:PX] / PX
    row = np.floor(v * courses)
    half = width / 2
    def gap(t, count):                                    # signed distance to the nearest joint, in metres
        t = t * count
        return (t - np.round(t)) * size / count
    dv, du = gap(v, courses), gap(u + (row % 2) * shift / across, across)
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


def banded(base, normal, orm, share):
    """A band of plaster across the lower part of the picture, standing out a little from the bricks."""
    other = [pixels(READY / f"plaster_{kind}.png") for kind in ("base", "normal", "orm")]
    rows = np.arange(PX)
    white = (rows > PX * .08) & (rows < PX * (.08 + share))
    for own, plaster in zip((base, normal, orm), other):
        own[white] = np.float32(plaster.reshape(own.shape) if plaster.shape == own.shape else plaster)[white]
    for row, tilt in ((int(PX * .08), .75), (int(PX * (.08 + share)), -.75)):                # its two edges
        normal[max(0, row - 3):row + 3] = (.5, .5 + tilt * .45, .75)
        orm[max(0, row - 6):row + 6, :, 0] *= .7
    return base


def glazing(size):
    """Panes of half a metre by one in white iron bars, drawn here. Each pane differs a little."""
    dice = np.random.default_rng(5)
    v, u = np.mgrid[0:PX, 0:PX] / PX * size
    bar = lambda t, step, half: np.clip((half - np.abs(t - np.round(t / step) * step)) * PX / size + .5, 0, 1)
    thick = np.maximum(bar(u, size, .05), np.maximum(bar(u, .5, .022), bar(v, 1, .022)))
    pane = dice.random((PX, PX))[(v // 1).astype(int), (u // .5).astype(int)]
    glass = np.float32([.10, .17, .18]) * (.75 + .6 * pane)[..., None]
    base = glass * (1 - thick)[..., None] + np.float32([.80, .80, .75]) * thick[..., None]
    down, across = np.gradient(gaussian_filter(thick, 1.2, mode="wrap"))
    slope = np.dstack([-across, down]).astype(np.float32) * 2.2
    slope += np.dstack([pane - .5, (pane * 7) % 1 - .5]) * .05 * (1 - thick)[..., None]
    return base, upright(slope), np.dstack([1 - .25 * bar(v, 1, .05), .1 + .05 * pane + .4 * thick, np.zeros((PX, PX))])


def track(size):
    """A railway that runs upwards in the picture, drawn here: rails, sleepers, and ballast that thins out at the sides."""
    dice = np.random.default_rng(3)
    v, u = np.mgrid[0:PX, 0:PX] / PX * size
    x = u - size / 2
    band = lambda t, half, soft=.012: np.clip((half - np.abs(t)) / soft + .5, 0, 1)
    grain = gaussian_filter(dice.normal(size=(PX, PX)), 3, mode="wrap")
    grain /= grain.std()
    step = (v % .8) - .4                                   # a sleeper every 80 cm
    sleeper = band(x + .03 * np.sin(np.floor(v / .8) * 2.1), 1.2) * band(step, .13)
    rail = np.maximum(band(x - .84, .045), band(x + .84, .045))                # broad gauge, 1676 mm
    wear = .8 + .25 * dice.random(int(size / .8) + 1)[(v // .8).astype(int)] + .06 * grain
    base = np.float32([.42, .37, .31]) * (1 + .16 * grain)[..., None]
    base = base * (1 - sleeper)[..., None] + (np.float32([.25, .18, .13]) * wear[..., None]) * sleeper[..., None]
    base = base * (1 - rail)[..., None] + np.float32([.40, .33, .29]) * rail[..., None]
    high = .5 * sleeper + 1.2 * rail + .22 * grain
    down, across = np.gradient(gaussian_filter(high, 1.2, mode="wrap"))
    shade = np.clip(1 - .5 * np.clip(blur(high, 9) - high, 0, 1), 0, 1)
    alpha = np.maximum(np.clip((1.75 + .14 * grain - np.abs(x)) / .25, 0, 1), sleeper)
    return np.dstack([base, alpha]), upright(np.dstack([-across, down]).astype(np.float32) * 2.5), np.dstack([shade, .95 - .45 * rail, np.zeros((PX, PX))])


def ground(library):
    """All kinds of ground under each other in two pictures, for the shader that mixes them:
    ground_base: colour; ground_relief: red and green lean to the right and upwards, blue is the height."""
    kinds = sorted((n for n in library if "ground" in library[n]), key=lambda n: library[n]["ground"])
    base, relief = [], []
    for name in kinds:
        base.append(Image.open(READY / f"{name}_base.png").convert("RGB").resize((WEB_PX, WEB_PX), Image.LANCZOS))
        height = pixels(download(library[name]["from"])["height"], "L")
        low, high = np.percentile(height, (2, 98))
        height = np.asarray(Image.fromarray(np.clip((height - low) / (high - low), 0, 1)).resize((WEB_PX, WEB_PX), Image.BOX))
        relief.append(np.dstack([shrink(pixels(READY / f"{name}_normal.png"))[..., :2], height]))
    Image.fromarray(np.vstack([np.asarray(b) for b in base])).save(WEB / "ground_base.webp", quality=86, method=6)
    Image.fromarray((np.vstack(relief) * 255 + .5).astype(np.uint8)).save(WEB / "ground_relief.avif", quality=82, subsampling="4:4:4", speed=4)
    return {"sizes": [library[n]["size"] for n in kinds], "kinds": [n.removeprefix("ground-") for n in kinds]}


def prepare(name, how):
    if how["from"].startswith("drawn:"):
        return write(name, how, *{"glazing": glazing, "track": track}[how["from"][6:]](how["size"]))
    maps = download(how["from"])
    colour, height = linear(pixels(maps["color"])), pixels(maps["height"], "L")
    if "even" in how:                                     # no blotches that would show the repeat
        colour *= (colour.mean((0, 1)) / blur(colour, PX / 9)) ** how["even"]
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
        ao = pixels(maps["ao"], "L") if "ao" in maps else occlusion(height)
        orm = np.dstack([ao, pixels(maps["roughness"], "L"), np.zeros((PX, PX), np.float32)])
    orm[..., 0] = np.clip(orm[..., 0] / np.percentile(orm[..., 0], 85), 0, 1)     # open places are fully lit
    if "rough" in how:
        low, high = np.percentile(orm[..., 1], (2, 98))
        orm[..., 1] = np.interp(orm[..., 1], (low, high), how["rough"])
    slope = slopes(pixels(maps["normal"]))
    slope = (slope - slope.mean((0, 1))) * how.get("relief", 1)
    if "deep" in how:                                     # the larger unevenness, which normal maps often lack
        down, across = np.gradient(blur(np.pad(height, 32, "wrap"), 5))
        slope += np.dstack([-across, down])[32:-32, 32:-32] * how["deep"] * PX / how["size"]
    normal = upright(slope)
    if "joints" in how:
        cut_joints(base, normal, orm, *how["joints"], how["size"])
    if how.get("fallen"):
        base = fallen(base, normal, orm)
    if how.get("banded"):
        base = banded(base, normal, orm, how["banded"])
    return write(name, how, base, normal, orm)


def write(name, how, base, normal, orm):
    for kind, data in (("base", base), ("normal", normal), ("orm", orm)):
        image = Image.fromarray((np.clip(data, 0, 1) * 255 + .5).astype(np.uint8))
        image.save(READY / f"{name}_{kind}.png")
        if how.get("baked") or "ground" in how:
            continue
        if kind == "normal":
            Image.fromarray((shrink(data) * 255 + .5).astype(np.uint8)).save(WEB / f"{name}_normal.avif", quality=88, subsampling="4:4:4", speed=4)
        else:
            image.resize((WEB_PX, WEB_PX), Image.LANCZOS).save(WEB / f"{name}_{kind}.webp", quality=80, method=6)
    return name


if __name__ == "__main__":
    library = json.loads((HERE / "textures.json").read_text())
    for folder in (SOURCE, READY, WEB):
        folder.mkdir(parents=True, exist_ok=True)
    wanted = sys.argv[1:] or [n for n in library if not (READY / f"{n}_orm.png").exists() or not (library[n].get("baked") or "ground" in library[n] or (WEB / f"{n}_orm.webp").exists())]
    with ThreadPoolExecutor(4) as pool:
        for done in pool.map(lambda n: prepare(n, library[n]), wanted):
            print(done)
    known = {n: {k: t[k] for k in ("size", "use")} for n, t in library.items() if not t.get("baked") and "ground" not in t}
    laid_on = [n for n in known if library[n].get("alpha") or library[n].get("fallen")]
    (WEB / "materials.json").write_text(json.dumps({"surfaces": {n: t for n, t in known.items() if n not in laid_on}, "stains": {n: known[n] for n in laid_on}, "cutouts": {"trim-open": "trim", "props-open": "props"}, "ground": ground(library)}, indent=1) + "\n")

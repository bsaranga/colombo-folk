"""Makes the plants of the city: near versions, far pictures, and what the browser has to know about them.

    python3 make.py            fetch what is missing, then about a minute in Blender

out:  ../../viewer/library/plants.glb          the near versions, one material for each plant
      ../../viewer/library/plants_near.webp    pictures of their clumps of leaves
      ../../viewer/library/plants_far.webp, plants_far_normal.webp    every plant from 40 directions
      ../../viewer/library/plants.json         sizes, and where each is on those pictures
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = Path(__file__).resolve().parent
WEB = HERE.parent.parent / "viewer" / "library"
BLENDER = os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
sys.path.insert(0, str(HERE.parent.parent / "generator"))
from mesh import Mesh  # noqa: E402


def spread(image):
    """Gives see-through pixels the colour of the nearest leaf, so that no dark rims show when the picture is made smaller."""
    pixels = np.asarray(image.convert("RGBA")).copy()
    near = ndimage.distance_transform_edt(pixels[..., 3] < 90, return_distances=False, return_indices=True)
    pixels[..., :3] = pixels[..., :3][near[0], near[1]]
    return pixels


def richer(pixels, much=1.22):
    """A little more colour, because the light in the game takes some away."""
    rgb = pixels[..., :3].astype(np.float32)
    grey = rgb @ np.float32([.3, .59, .11])
    pixels[..., :3] = (grey[..., None] + (rgb - grey[..., None]) * much).clip(0, 255)
    return pixels


def main():
    subprocess.run([sys.executable, str(HERE / "fetch.py")], check=True)
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder)
        subprocess.run([BLENDER, "-b", "-Y", "--factory-startup", "--python-exit-code", "1", "--python", str(HERE / "model.py"), "--", folder], check=True, stdout=None if "-v" in sys.argv else subprocess.DEVNULL)
        Image.fromarray(richer(spread(Image.open(out / "near_base.png")))).save(WEB / "plants_near.webp", quality=82, method=6, exact=True)
        base, normal = richer(spread(Image.open(out / "far_base.png"))), spread(Image.open(out / "far_normal.png"))
        Image.fromarray(base).save(WEB / "plants_far.webp", quality=82, method=6, exact=True)
        Image.fromarray(normal[..., :3]).save(WEB / "plants_far_normal.webp", quality=82, method=6)
        shapes, light = np.load(out / "near.npz"), Mesh()
        about = json.loads((out / "about.json").read_text())
        for name in about["plants"]:
            light.add(name, *(shapes[f"{name}:{k}"] for k in ("at", "normal", "uv", "colour", "index")))
        (WEB / "plants.glb").write_bytes(light.glb("plants", {}))
        (WEB / "plants.json").write_text(json.dumps(about, indent=1) + "\n")
    for name, plant in about["plants"].items():
        print(f"{name:13} {plant['height']:5.1f} m high, {plant['was']:>9,} triangles -> {plant['triangles']}")


if __name__ == "__main__":
    main()

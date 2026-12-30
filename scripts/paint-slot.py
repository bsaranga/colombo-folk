#!/usr/bin/env python3
"""Paint what a slot describes, from both sides of the map, and put it on the map.

in:   data/slots/<slug>.md, drawn and written in the studio (web/Studio)
out:  data/slots/work/<slug>/           templates and raw paintings, not kept in git
      data/assets/<slug>[-larboard].webp and entries in data/assets/sprites.json
      web/wwwroot/sprites/, web/Data/sprites.json and web/Data/buildings.json

The slot becomes a plain block, drawn from the map's exact camera angle: the template.
The model paints over it, because models do not follow angles given only in words. The
side of the map that sees the slot's front is painted first. The other side gets that
painting as well, so that both show the same thing.

Uses FLUX.2 klein 4B through mflux, about two minutes and 10 GB of memory for both sides.
Set MFLUX if the program is installed somewhere else. Needs Pillow, numpy, scipy and shapely.

    paint-slot.py <slug>
    paint-slot.py --remove <slug>       take it off the map again and delete its pictures

Lines that start with "step: " are progress, shown in the studio.
"""
import os
import random
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image

from slots import SLOTS, STYLE, backdrop, describe_view, draw_template, faces_starboard, is_slug, lay_out, place, read_slot, remove

MFLUX = os.environ.get("MFLUX", str(Path.home() / ".local/share/mflux-venv/bin/mflux-generate-flux2-edit"))

FIT = ("It fills the block exactly: same footprint, same corners, same direction of the walls, same viewing angle, same size.")
FRONT = "Replace the plain grey block with {what}. {view} {fit} {style}"
# The rear does not repeat the whole description, or "a tower at the front" would be painted
# in front. Something tall has to be named, or it would be left out.
REAR = ("The second image shows the front of a building. Replace the plain grey block in the first image with the rear view of that same "
        "building. We are standing behind it and see its plain back wall, with a few small windows and no door, and one long side wall with the "
        "same windows as in the second image. The entrance front faces away from us and is hidden{tall}. {view} Same colours and materials. {fit} {style}")
# For a prompt that says what the back looks like, after "Back:".
BACK = ("The second image shows the front of a building. Replace the plain grey block in the first image with the back of that same building: "
        "{back}. The front, and everything that stands before it, faces away from us and is hidden. {view} "
        "Same colours and materials as in the second image. {fit} {style}")
TALL = r"\b(bell tower|clock tower|tower|spire|steeple|minarets?|dome|chimneys?|stupa|gopuram|belfry|turrets?|mast)\b"
PLACE = ("Replace the plain grey block with {what}. It is a piece of land, not a building: it stands on the block's footprint and rises no "
         "higher than the block. Same corners, same viewing angle, same size. {style}")


def paint(images, prompt, target, seed):
    width, height = Image.open(images[0]).size
    target.unlink(missing_ok=True)
    run = subprocess.run([MFLUX, "--model", "flux2-klein-4b", "-q", "8", "--steps", "4", "--seed", str(seed),
                          "--width", str(width), "--height", str(height), "--mlx-cache-limit-gb", "2",
                          "--image-paths", *map(str, images), "--prompt", prompt, "--output", str(target)],
                         capture_output=True, text=True)
    if run.returncode or not target.exists():
        sys.exit(f"The image model failed: {run.stderr[-600:].strip() or 'it wrote no picture'}")


def generate(slug):
    slot = read_slot(slug)
    corners, shape, middle = lay_out(slot)
    colour, colour_name = backdrop(slot["prompt"])
    work = SLOTS / "work" / slug
    work.mkdir(parents=True, exist_ok=True)
    order = ["starboard", "larboard"] if faces_starboard(corners) else ["larboard", "starboard"]
    # A place has no back. Shown its first painting, the model would copy it, outline and all,
    # so both sides are painted from their own template with the same seed.
    is_place = slot["kind"] == "other"
    texts = (PLACE, PLACE) if is_place else (FRONT, BACK if slot["back"] else REAR)
    seed = random.randrange(1, 10_000)      # so that generating again gives something new
    tall = re.search(TALL, slot["prompt"], re.I)
    views, first = [], None
    for number, (side, text) in enumerate(zip(order, texts), 1):
        print(f"step: Painting the {side} side ({number} of 2)", flush=True)
        template, scale, anchor = draw_template(shape, slot["height"], side, colour)
        template.save(work / f"{side}-template.png")
        prompt = text.format(what=slot["prompt"], back=slot["back"], tall=f"; its {tall[1].lower()} rises behind the roof at the far end" if tall else "",
                             view=describe_view(corners, side), fit=FIT, style=STYLE.format(colour_name))
        painting = work / f"{side}-painting.png"
        paint([work / f"{side}-template.png", *([first] if first and not is_place else [])], prompt, painting, seed)
        first = painting
        views.append((side, scale, anchor))
    place(slug, slot, shape, middle, colour, views)


if __name__ == "__main__":
    *flags, slug = sys.argv[1:]
    if not is_slug(slug):
        sys.exit(f"There is no slot called {slug}")
    if flags != ["--remove"] and not read_slot(slug)["prompt"]:
        sys.exit("This slot has no prompt yet. Write one, or let the agent do it.")
    remove(slug) if flags == ["--remove"] else generate(slug)

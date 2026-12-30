#!/usr/bin/env python3
"""Paint the landmark guides with an image model running on this computer.

in:   data/assets/guides/<name>.png and guides.json (from landmark-guides.py)
out:  <folder>/<name>.png, one painting per guide

Uses FLUX.2 klein 4B through mflux (Apple silicon). Each painting takes about a
minute and 10 GB of memory, so they run one after another. Paintings that already
exist are kept: delete one to paint it again.

    paint-guides.py <folder> [name ...]
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

GUIDES = Path(__file__).resolve().parent.parent / "data" / "assets" / "guides"
MFLUX = os.environ.get("MFLUX", str(Path.home() / ".local/share/mflux-venv/bin/mflux-generate-flux2-edit"))

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
guides = json.loads((GUIDES / "guides.json").read_text())
failed = []
for name in sys.argv[2:] or guides:
    target, guide = out / f"{name}.png", GUIDES / f"{name}.png"
    if target.exists():
        continue
    width, height = Image.open(guide).size
    started = time.time()
    run = subprocess.run([MFLUX, "--model", "flux2-klein-4b", "-q", "8", "--steps", "4", "--seed", "1",
                          "--width", str(width), "--height", str(height), "--mlx-cache-limit-gb", "2",
                          "--image-paths", str(guide), "--prompt", guides[name]["prompt"], "--output", str(target)],
                         capture_output=True, text=True)
    ok = run.returncode == 0 and target.exists()
    print(f"{name}: {'painted' if ok else 'FAILED'} in {time.time() - started:.0f} s", flush=True)
    if not ok:
        failed.append(name)
        print(run.stderr[-1500:], flush=True)
sys.exit(1 if failed else 0)

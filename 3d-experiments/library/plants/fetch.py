"""Fetches the free plants named in plants.json from https://polyhaven.com (all CC0) into source/.

    python3 fetch.py
"""
import hashlib
import json
import ssl
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import certifi

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "source"


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "texture-library-script/1.0"})
    return urllib.request.urlopen(request, timeout=300, context=ssl.create_default_context(cafile=certifi.where())).read()


def fetch(asset):
    """The .blend file of a model, with its pictures beside it."""
    if (SOURCE / asset / "done").exists():
        return f"{asset}: there"
    entry = json.loads(get(f"https://api.polyhaven.com/files/{asset}"))["blend"]["1k"]["blend"]
    wanted = {f"{asset}.blend": entry} | entry.get("include", {})
    for name, file in wanted.items():
        path = (SOURCE / asset / name).resolve()
        if not path.is_relative_to(SOURCE / asset):
            sys.exit(f"{asset}: {name} wants to be written outside its folder")
        data = get(file["url"])
        if hashlib.md5(data).hexdigest() != file["md5"]:
            sys.exit(f"{asset}: {name} arrived damaged")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (SOURCE / asset / "done").touch()
    return f"{asset}: {sum(f['size'] for f in wanted.values()) / 1e6:.0f} MB"


if __name__ == "__main__":
    assets = sorted({p["from"] for p in json.loads((HERE / "plants.json").read_text()).values() if "from" in p})
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(fetch, assets):
            print(line, flush=True)

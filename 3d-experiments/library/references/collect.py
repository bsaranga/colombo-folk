#!/usr/bin/env python3
"""Fetch the reference pictures from Wikimedia Commons and write README.md, the index.

    python3 collect.py

references.json is ours to edit: which picture, what it shows, and what to take from it.
Author and licence are filled in from Commons. Asks politely, one request at a time.
"""
import html
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIST, PICTURES = HERE / "references.json", HERE / "pictures"


def fetch(url):
    for wait in (0, 5, 15, 30):
        time.sleep(wait + .5)
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "reference-library-script/1.0"}), timeout=60).read()
        except OSError as problem:
            error = problem
    raise SystemExit(f"{url}: {error}")


def plain(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def credits(titles):
    """Page, author, licence and picture address for each Commons title."""
    found = {}
    for i in range(0, len(titles), 25):
        query = dict(action="query", format="json", formatversion=2, prop="imageinfo", iiprop="url|extmetadata", iiurlwidth=960, titles="|".join(titles[i:i + 25]))
        for page in json.loads(fetch("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(query)))["query"]["pages"]:
            info = page["imageinfo"][0]
            meta = lambda key: plain(info["extmetadata"].get(key, {}).get("value"))
            found[page["title"]] = {"page": info["descriptionurl"], "picture": info["thumburl"], "author": meta("Artist")[:80] or "unknown",
                                    "licence": meta("LicenseShortName"), "licence_page": meta("LicenseUrl")}
    return found


def index(entries):
    """README.md: the pictures by building element."""
    elements = sorted({e for x in entries for e in x["elements"]})
    out = ["# Reference pictures", "",
           "Real buildings to model from: Dutch and British colonial, mostly Colombo and Galle. Study them for form and proportion.",
           "Do not copy pixels into game textures: most licences are share-alike.", "",
           "Edit `references.json`, then run `python3 collect.py` to fetch pictures and rebuild this page.", "",
           "Jump to: " + ", ".join(f"[{e}](#{e.replace(' ', '-')})" for e in elements), ""]
    for element in elements:
        out += [f"## {element}", "", "| Picture | Style | Take from it |", "|---|---|---|"]
        for x in entries:
            if element in x["elements"]:
                out.append(f"| <img src=\"pictures/{x['file']}\" width=\"260\"> | {x['style']} | {x['note']} |")
        out.append("")
    out += ["## Credits", "", "| File | Author | Licence |", "|---|---|---|"]
    for x in sorted(entries, key=lambda x: x["file"]):
        licence = f"[{x['licence']}]({x['licence_page']})" if x["licence_page"] else x["licence"]
        out.append(f"| [{x['file']}]({x['page']}) | {x['author'].replace('|', ' ')} | {licence} |")
    (HERE / "README.md").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    entries = json.loads(LIST.read_text())
    new = [x for x in entries if "licence" not in x or not (PICTURES / x["file"]).exists()]
    if new:
        PICTURES.mkdir(exist_ok=True)
        known = credits([x["commons"] for x in new])
        for x in new:
            facts = known[x["commons"]]
            if not (PICTURES / x["file"]).exists():
                (PICTURES / x["file"]).write_bytes(fetch(facts["picture"]))
            x.update({k: facts[k] for k in ("page", "author", "licence", "licence_page")})
            LIST.write_text(json.dumps(entries, indent=1, ensure_ascii=False) + "\n")
    index(entries)
    print(len(entries), "pictures")

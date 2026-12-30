"""Finds photographs of a place: on Wikimedia Commons and Openverse, whose pictures have open
licences, and on any web page. A photo is a dict with title, about, url, page, licence, credit.
"""
import html
import io
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw, ImageFont

AGENT = "Mozilla/5.0 (compatible; photo-finder/1.0)"        # says nothing about the project or its owner
COMMONS, OPENVERSE = "https://commons.wikimedia.org/w/api.php?", "https://api.openverse.org/v1/images/?"
Image.MAX_IMAGE_PIXELS = 60_000_000


class _Checked(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _check(url):
    """Addresses come from web pages and from a model, so nothing on this computer or its
    network may be opened with them."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("not a web address")
    for *_, address in socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(address[0].split("%")[0]).is_global:
            raise ValueError("not a public address")


def get(url, most=15_000_000):
    """Returns the content and the address it finally came from."""
    url = urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%~")
    _check(url)
    with urllib.request.build_opener(_Checked).open(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=20) as reply:
        data = reply.read(most + 1)
        if len(data) > most:
            raise ValueError("too large")
        return data, reply.url


def _plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())[:200]


def _commons(**query):
    query = {"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|extmetadata|mime", "iiurlwidth": 1024, **query}
    pages = json.loads(get(COMMONS + urllib.parse.urlencode(query))[0]).get("query", {}).get("pages", {}).values()
    found = []
    for page in sorted(pages, key=lambda p: p.get("index", 0)):
        info = (page.get("imageinfo") or [{}])[0]
        if info.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        meta = {k: _plain(str(v.get("value"))) for k, v in info.get("extmetadata", {}).items()}
        found.append({"title": page["title"].removeprefix("File:"), "about": meta.get("ImageDescription", ""), "url": info["thumburl"],
                      "page": info["descriptionurl"], "licence": meta.get("LicenseShortName", ""), "credit": meta.get("Artist", "")})
    return found


def _openverse(words):
    results = json.loads(get(OPENVERSE + urllib.parse.urlencode({"q": words, "page_size": 10}))[0])["results"]
    return [{"title": _plain(r.get("title")), "about": "", "url": r["url"], "page": r["foreign_landing_url"],
             "licence": f"CC {r['license']} {r.get('license_version') or ''}".strip().upper(), "credit": _plain(r.get("creator"))}
            for r in results if r.get("source") != "wikimedia"]


def search(words):
    """Photos for these words. One source failing does not matter as long as the other answers."""
    with ThreadPoolExecutor() as pool:
        tasks = [pool.submit(_commons, generator="search", gsrsearch=words, gsrnamespace=6, gsrlimit=12), pool.submit(_openverse, words)]
    found, problems = [], []
    for task in tasks:
        try:
            found += task.result()
        except (OSError, ValueError, KeyError) as e:
            problems.append(e)
    if len(problems) == len(tasks):
        raise ValueError(f"the photo search failed: {problems[0]}")
    return found


def nearby(lat, lon, metres):
    """Photos taken close to a position."""
    return _commons(generator="geosearch", ggsnamespace=6, ggscoord=f"{lat}|{lon}", ggsradius=metres, ggslimit=16)


def on_page(url):
    """The pictures on a web page, those it calls its main one first."""
    data, base = get(url, 5_000_000)
    text = data.decode("utf-8", "replace")
    title = _plain((re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I) or [None, ""])[1])
    found = {}
    for tag in re.findall(r"<(?:meta|img)\b[^>]*>", text, re.I):
        attributes = {k.lower(): html.unescape(a or b) for k, a, b in re.findall(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""", tag)}
        is_main = attributes.get("property", attributes.get("name", "")) in ("og:image", "twitter:image")
        source = attributes.get("content") if is_main else attributes.get("data-src") or attributes.get("src")
        if not source or source.startswith("data:") or re.search(r"\.(svg|gif)\b|logo|icon|avatar|sprite", source, re.I):
            continue
        address = urllib.parse.urljoin(base, source)
        if is_main or address not in found:
            found[address] = {"title": title, "about": _plain(attributes.get("alt")), "url": address, "page": base, "licence": "unknown", "credit": "", "main": is_main}
    return sorted(found.values(), key=lambda p: not p["main"])[:16]


def load(photo, size=1024):
    """The photo itself, or None if it cannot be had or is too small to be of use."""
    try:
        image = Image.open(io.BytesIO(get(photo["url"])[0]))
        image.draft("RGB", (size, size))
        image = image.convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    image.thumbnail((size, size))
    return image if min(image.size) >= 200 else None


def sheet(numbered):
    """One picture showing many, each with its number: much cheaper to look at than all of them."""
    width, height, columns = 320, 240, 4
    rows = -(-len(numbered) // columns)
    page = Image.new("RGB", (columns * width, rows * height), "white")
    draw, font = ImageDraw.Draw(page), ImageFont.load_default(26)
    for i, (number, image) in enumerate(numbered):
        small = image.copy()
        small.thumbnail((width - 6, height - 6))
        x, y = i % columns * width, i // columns * height
        page.paste(small, (x + 3, y + 3))
        draw.rectangle((x + 3, y + 3, x + 12 + 16 * len(str(number)), y + 35), fill="black")
        draw.text((x + 8, y + 3), str(number), fill="white", font=font)
    return page

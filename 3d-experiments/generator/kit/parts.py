"""The parts kit. Each part is made twice: `high`, with every slat and moulding, and `low`,
the simple shape that goes into the game with the high one baked on to it.

In `high`, a face's material is what it is made of. In `low`, it is the colour slot that a
building fills in: "joinery" (painted timber), "trim" (mouldings), "walls", or "plain" (as baked).
`card` is the flat stand-in for the far version: rectangles (slot, x0, x1, z0, z1).

To add a part: write a class with @part like the ones below, run bake.py, and name it in
../recipe.schema.json. More in ../docs/kit.md.
"""
import math
import random

from shapes import TAU, arch, circle

PARTS = {}


def part(name, **facts):
    """Register a class with `high`, `low` and optionally `card`."""
    def keep(cls):
        PARTS[name] = {"about": cls.__doc__, "high": cls.high, "low": cls.low, "card": getattr(cls, "card", None), "bevel": facts.pop("bevel", .006), "facts": facts}
        return cls
    return keep


# --- shared pieces -------------------------------------------------------------------------
def louvres(p, x0, x1, z0, z1, y, material, rail=.075, middle=True, pitch=.055):
    """A louvred leaf, front at y."""
    x0, x1 = sorted((x0, x1))
    for a, b in ((x0, x0 + rail), (x1 - rail, x1)):
        p.box(a, b, y, y + .045, z0, z1, material)
    rails = [(z0, z0 + .13), (z1 - .1, z1)] + ([((z0 + z1) / 2 - .05, (z0 + z1) / 2 + .05)] if middle else [])
    for a, b in rails:
        p.box(x0 + rail, x1 - rail, y, y + .045, a, b, material)
    p.box(x0 + rail, x1 - rail, y + .04, y + .045, z0 + .1, z1 - .08, "dark", skip="klrtb")
    z = z0 + .15
    while z < z1 - .11:
        if not any(a - .02 < z < b + .02 for a, b in rails):
            c, s = math.cos(math.radians(40)), math.sin(math.radians(40))
            d, t = .034, .005
            pts = [(-d * c - t * s, -d * s + t * c), (-d * c + t * s, -d * s - t * c), (d * c + t * s, d * s - t * c), (d * c - t * s, d * s + t * c)]
            v = [(x, y + .024 + a, z + b) for x in (x0 + rail, x1 - rail) for a, b in pts]
            p.add(v, [((i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4), [(x0, i * .07), (x0, i * .07 + .06), (x1, i * .07 + .06), (x1, i * .07)]) for i in range(4)], material)
        z += pitch


def panel(p, x0, x1, z0, z1, y, material, panels=1, rail=.09):
    """A solid leaf with raised and fielded panels, front at y."""
    x0, x1 = sorted((x0, x1))
    p.box(x0, x1, y + .02, y + .05, z0, z1, material)
    tall = (z1 - z0) / panels
    p.box(x0, x0 + rail, y, y + .02, z0, z1, material)
    p.box(x1 - rail, x1, y, y + .02, z0, z1, material)
    for i in range(panels + 1):
        a = z0 + tall * i
        p.box(x0 + rail, x1 - rail, y, y + .02, max(z0, a - rail / 2 - (rail / 2 if i == panels else 0)), min(z1, a + rail / 2 + (rail / 2 if i == 0 else 0)), material)
    for i in range(panels):
        a, b = z0 + tall * i + rail + .025, z0 + tall * (i + 1) - rail - .025
        c, d, g = x0 + rail + .03, x1 - rail - .03, .05
        if b - a > .12 and d - c > .1:
            v = [(c, y + .02, a), (d, y + .02, a), (d, y + .02, b), (c, y + .02, b), (c + g, y + .002, a + g), (d - g, y + .002, a + g), (d - g, y + .002, b - g), (c + g, y + .002, b - g)]
            flat = lambda f: [(v[i][0], v[i][2]) for i in f]
            p.add(v, [(f, flat(f)) for f in ((4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))], material)


def panes(p, x0, x1, z0, z1, y, material, across, rows, bar=.026, rail=.05):
    """A glazed frame: glass with bars in front, front at y."""
    p.box(x0, x1, y + .035, y + .04, z0, z1, "glass", skip="klrtb")
    for a, b in ((x0, x0 + rail), (x1 - rail, x1)):
        p.box(a, b, y, y + .04, z0, z1, material)
    for a, b in ((z0, z0 + rail * 1.3), (z1 - rail, z1)):
        p.box(x0 + rail, x1 - rail, y, y + .04, a, b, material)
    for i in range(1, across):
        x = x0 + rail + (x1 - x0 - 2 * rail) * i / across
        p.box(x - bar / 2, x + bar / 2, y + .008, y + .036, z0 + rail, z1 - rail, material)
    for i in range(1, rows):
        z = z0 + rail + (z1 - z0 - 2 * rail) * i / rows
        p.box(x0 + rail, x1 - rail, y + .008, y + .036, z - bar / 2, z + bar / 2, material)


def fan(p, r, z, y, material, spokes=6, rim=.05):
    """A half-round light with radiating bars."""
    half = [(r, z)] + [(r * math.cos(math.pi * i / 28), z + r * math.sin(math.pi * i / 28)) for i in range(1, 28)] + [(-r, z)]
    p.prism(half, y + .035, y + .04, "glass", back=False, sides=False)
    for a, b in ((r - rim, r), (r * .3, r * .3 + .03)):
        out = [(b * math.cos(math.pi * i / 28), z + b * math.sin(math.pi * i / 28)) for i in range(29)]
        inn = [(a * math.cos(math.pi * i / 28), z + a * math.sin(math.pi * i / 28)) for i in range(28, -1, -1)]
        p.prism(out + inn, y, y + .036, material, back=False)
    p.box(-r, r, y, y + .04, z - .03, z + .03, material)
    for i in range(1, spokes):
        a = math.pi * i / spokes
        p.tube([(r * .3 * math.cos(a), y + .02, z + r * .3 * math.sin(a)), ((r - rim) * math.cos(a), y + .02, z + (r - rim) * math.sin(a))], .013, material, 6)


def hinge(p, x, z, y, side, long=.3):
    p.box(x, x + side * long, y - .012, y, z, z + .035, "iron")
    p.tube([(x, y - .012, z - .02), (x, y - .012, z + .055)], .014, "iron", 8)


def half_disc(r, z, n, x=0.0):
    return [(x + r * math.cos(math.pi * i / n), z + r * math.sin(math.pi * i / n)) for i in range(n + 1)]


ARCHITRAVE = [(0, .14), (0, -.045), (.045, -.045), (.052, -.062), (.115, -.062), (.125, -.085), (.155, -.085), (.17, -.03), (.17, 0)]
TIMBER = [(0, .12), (0, -.03), (.055, -.03), (.055, -.06), (.13, -.06), (.13, 0)]


# --- windows ----------------------------------------------------------------------------------
@part("window-sash", kind="window", style="british", opening=[1.15, 2.2, "flat"], width=2.7, sill=.75, top=.45)
class Sash:
    """Tall sash window with a cornice, and louvred shutters folded back."""
    card = [("plain", -.76, .76, -.14, 2.64), ("joinery", -1.32, -.76, -.02, 2.22), ("joinery", .76, 1.32, -.02, 2.22)]

    def high(p):
        w, h = 1.15, 2.2
        p.ring(ARCHITRAVE, "white", w, h)
        for z0, z1, y in ((0, h / 2 + .02, .07), (h / 2 - .02, h, .035)):
            panes(p, -w / 2 + .03, w / 2 - .03, z0, z1, y, "white", 3, 2)
        p.box(-w / 2 - .24, w / 2 + .24, -.13, .14, -.07, 0, "white")
        p.box(-w / 2 - .19, w / 2 + .19, -.08, 0, -.13, -.07, "white")
        p.at(0, 0, h + .17).extrude([(0, 0), (.03, 0), (.03, .1), (.06, .12), (.1, .16), (.17, .18), (.17, .235), (0, .27)], -w / 2 - .25, w / 2 + .25, "white", True)
        p.at()
        for s in (-1, 1):
            louvres(p, s * (w / 2 + .185), s * (w / 2 + .185 + .56), 0, h, -.075, "paint")
            for z in (.25, h - .3):
                hinge(p, s * (w / 2 + .185), z, -.075, s, .2)
            p.box(s * (w / 2 + .1) - .035, s * (w / 2 + .1) + .035, -.12, -.03, h + .03, h + .19, "white")

    def low(p):
        w, h = 1.15, 2.2
        p.ring([(0, .1), (0, -.05), (.155, -.078), (.17, 0)], "trim", w, h)
        p.box(-w / 2, w / 2, .06, .1, 0, h, "plain", skip="klrtb")
        p.box(-w / 2 - .24, w / 2 + .24, -.13, .1, -.13, 0, "trim", skip="k")
        p.at(0, 0, h + .17).extrude([(.03, 0), (.05, .12), (.17, .18), (.17, .235), (0, .27)], -w / 2 - .25, w / 2 + .25, "trim", True)
        p.at()
        for s in (-1, 1):
            p.box(s * (w / 2 + .185), s * (w / 2 + .745), -.076, -.01, 0, h, "joinery", skip="k")


@part("window-louvre", kind="window", style="any", opening=[1.2, 2.6, "flat"], width=1.6, sill=.0, top=.2)
class Louvre:
    """French window: louvred leaves, closed, with a glazed light above. Opens on to a verandah."""
    card = [("trim", -.75, .75, 2.05, 2.75), ("joinery", -.6, .6, 0, 2.05), ("trim", -.75, -.6, 0, 2.05), ("trim", .6, .75, 0, 2.05)]

    def high(p):
        w, h = 1.2, 2.6
        p.ring([(0, .14), (0, -.03), (.05, -.03), (.06, -.05), (.13, -.05), (.15, 0)], "white", w, h)
        p.box(-w / 2, w / 2, -.01, .12, 2.02, 2.1, "white")
        panes(p, -w / 2, w / 2, 2.1, h, .06, "white", 4, 1)
        for s in (-1, 1):
            louvres(p, s * .008, s * w / 2, .62, 2.02, .045, "paint", middle=False)
            panel(p, s * .008, s * w / 2, .02, .62, .045, "paint")
            p.turned([(0, 0), (.02, .01), (.02, .03), (0, .04)], "brass", 12, s * .06, .03, 1.02)

    def low(p):
        w, h = 1.2, 2.6
        p.ring([(0, .1), (0, -.035), (.14, -.05), (.15, 0)], "trim", w, h)
        p.box(-w / 2, w / 2, .05, .1, 2.05, h, "trim", skip="klrtb")
        p.box(-w / 2, w / 2, .05, .1, 0, 2.05, "joinery", skip="klrtb")


@part("window-arch", kind="window", style="british", opening=[1.3, 2.6, "round"], width=1.9, sill=.6, top=.35)
class ArchWindow:
    """Round-headed window: fanlight above louvred leaves, with a keystone and imposts."""
    card = [("trim", -.88, .88, 1.95, 2.9), ("joinery", -.65, .65, 0, 1.95), ("trim", -.88, -.65, -.12, 1.95), ("trim", .65, .88, -.12, 1.95)]

    def high(p):
        w, h, r = 1.3, 2.6, .65
        p.ring([(0, .14), (0, -.04), (.05, -.04), (.06, -.06), (.15, -.06), (.165, -.08), (.2, -.08), (.21, 0)], "white", w, h, "round", 32)
        fan(p, r, h - r, .05, "white", 7)
        for s in (-1, 1):
            louvres(p, s * .008, s * r, .02, h - r - .03, .05, "paint")
            p.box(s * (r - .0), s * (r + .24), -.1, .0, h - r - .09, h - r + .03, "white")
        p.prism([(-.09, h - .04), (.09, h - .04), (.13, h + .3), (-.13, h + .3)], -.13, 0, "white")
        p.box(-r - .24, r + .24, -.13, .14, -.07, 0, "white")
        p.box(-r - .19, r + .19, -.08, 0, -.13, -.07, "white")

    def low(p):
        w, h, r = 1.3, 2.6, .65
        p.ring([(0, .1), (0, -.045), (.195, -.075), (.21, 0)], "trim", w, h, "round", 8)
        p.prism(half_disc(r, h - r, 8), .055, .1, "trim", back=False, sides=False)
        p.box(-r, r, .055, .1, 0, h - r, "joinery", skip="klrtb")
        p.prism([(-.09, h - .04), (.09, h - .04), (.13, h + .3), (-.13, h + .3)], -.13, 0, "trim", back=False)
        p.box(-r - .24, r + .24, -.13, .1, -.13, 0, "trim", skip="k")


@part("window-dutch", kind="window", style="dutch", opening=[1.15, 2.0, "flat"], width=2.55, sill=.75, top=.3)
class DutchWindow:
    """Heavy teak frame, small panes above, solid shutters below, and the upper shutters folded back."""
    card = [("plain", -.75, .75, .95, 2.24), ("joinery", -.6, .6, 0, .95), ("joinery", -1.27, -.75, .95, 2.0), ("joinery", .75, 1.27, .95, 2.0), ("plain", -.75, -.6, 0, .95), ("plain", .6, .75, 0, .95)]

    def high(p):
        w, h, half = 1.15, 2.0, .92
        p.ring([(0, .16), (0, -.06), (.07, -.06), (.07, -.09), (.15, -.09), (.16, -.08), (.16, 0)], "teak", w, h)
        p.box(-w / 2 - .22, w / 2 + .22, -.15, 0, h + .16, h + .23, "teak")
        p.box(-w / 2 - .26, w / 2 + .26, -.16, .16, -.1, 0, "white")
        p.box(-w / 2, w / 2, -.05, .14, half - .05, half + .05, "teak")
        for s in (-1, 1):
            panel(p, s * .008, s * w / 2, .01, half - .05, .03, "paint")
            panes(p, min(s * .0, s * w / 2), max(s * .0, s * w / 2), half + .05, h, .06, "white", 2, 3)
            panel(p, s * (w / 2 + .17), s * (w / 2 + .69), half, h, -.105, "paint")
            for z in (half + .16, h - .2):
                hinge(p, s * (w / 2 + .17), z, -.105, s, .3)

    def low(p):
        w, h, half = 1.15, 2.0, .92
        p.ring([(0, .1), (0, -.065), (.15, -.09), (.16, 0)], "plain", w, h)
        p.box(-w / 2 - .22, w / 2 + .22, -.15, 0, h + .16, h + .23, "plain", skip="k")
        p.box(-w / 2 - .26, w / 2 + .26, -.16, .1, -.1, 0, "trim", skip="k")
        p.box(-w / 2, w / 2, .062, .1, half - .05, h, "plain", skip="klrtb")
        p.box(-w / 2, w / 2, .032, .1, 0, half - .05, "joinery", skip="klrb")
        for s in (-1, 1):
            p.box(s * (w / 2 + .17), s * (w / 2 + .69), -.106, -.01, half, h, "joinery", skip="k")


@part("window-barred", kind="window", style="any", opening=[.8, 1.1, "flat"], width=1.15, sill=1.5, top=.2)
class Barred:
    """High barred window for backs and sides."""
    card = [("plain", -.52, .52, -.1, 1.24)]

    def high(p):
        w, h = .8, 1.1
        p.ring(TIMBER, "teak", w, h)
        p.box(-w / 2 - .2, w / 2 + .2, -.13, .12, -.09, 0, "white")
        p.box(-w / 2, w / 2, .16, .17, 0, h, "dark", skip="klrtb")
        for i in range(1, 7):
            p.tube([(-w / 2 + w * i / 7, .07, 0), (-w / 2 + w * i / 7, .07, h)], .017, "iron", 8)
        for z in (h / 3, h * 2 / 3):
            p.box(-w / 2, w / 2, .06, .08, z - .018, z + .018, "iron")

    def low(p):
        w, h = .8, 1.1
        p.ring([(0, .07), (0, -.035), (.125, -.06), (.13, 0)], "plain", w, h)
        p.box(-w / 2, w / 2, .07, .1, 0, h, "plain", skip="klrtb")
        p.box(-w / 2 - .2, w / 2 + .2, -.13, .07, -.09, 0, "trim", skip="k")


# --- doors ------------------------------------------------------------------------------------
@part("door-dutch", kind="door", style="dutch", opening=[1.5, 3.0, "flat"], width=2.1, sill=0, top=.35)
class DutchDoor:
    """Stable door in two halves with iron straps, under a carved light, in a heavy teak frame."""
    card = [("plain", -.96, .96, 2.3, 3.32), ("joinery", -.75, .75, 0, 2.3), ("plain", -.96, -.75, 0, 2.3), ("plain", .75, .96, 0, 2.3)]

    def high(p):
        w, h, light = 1.5, 3.0, .68
        top = h - light
        p.ring([(0, .16), (0, -.06), (.08, -.06), (.08, -.095), (.17, -.095), (.21, -.07), (.21, 0)], "teak", w, h)
        p.at(0, 0, h + .2).extrude([(0, 0), (.1, 0), (.12, .05), (.17, .07), (.17, .12), (0, .13)], -w / 2 - .28, w / 2 + .28, "teak", True)
        p.at()
        p.box(-w / 2, w / 2, -.06, .14, top - .06, top + .05, "teak")
        p.box(-w / 2, w / 2, .1, .105, top, h, "glass", skip="klrtb")
        for r in (.2, .4, .58):
            p.tube([(r * 1.25 * math.cos(math.pi * k / 18), .06, top + .06 + r * math.sin(math.pi * k / 18)) for k in range(19)], .02, "white", 8)
        for k in range(1, 10):
            a = math.pi * k / 10
            p.tube([(.08 * math.cos(a), .06, top + .06), (.72 * math.cos(a), .06, top + .06 + .58 * math.sin(a))], .013, "white", 6)
        for s in (-1, 1):
            panel(p, s * .008, s * w / 2, .02, 1.12, .035, "paint")
            panel(p, s * .008, s * w / 2, 1.14, top - .06, .035, "paint")
            for z in (.22, .9, 1.28, top - .28):
                hinge(p, s * w / 2, z, .035, -s, .45)
            p.turned([(0, 0), (.035, .015), (.035, .05), (0, .07)], "brass", 16, s * .09, .015, 1.0)

    def low(p):
        w, h, top = 1.5, 3.0, 2.32
        p.ring([(0, .1), (0, -.065), (.17, -.095), (.21, 0)], "plain", w, h)
        p.at(0, 0, h + .2).extrude([(.1, 0), (.17, .07), (.17, .12), (0, .13)], -w / 2 - .28, w / 2 + .28, "plain", True)
        p.at()
        p.box(-w / 2, w / 2, .05, .1, top - .06, h, "plain", skip="klrtb")
        p.box(-w / 2, w / 2, .037, .1, 0, top - .06, "joinery", skip="klrb")


@part("door-arch", kind="door", style="british", opening=[1.7, 3.3, "round"], width=2.5, sill=0, top=.4)
class ArchDoor:
    """Panelled double door under a fanlight, with a moulded arch and keystone."""
    card = [("trim", -1.12, 1.12, 2.45, 3.68), ("joinery", -.85, .85, 0, 2.45), ("trim", -1.12, -.85, 0, 2.45), ("trim", .85, 1.12, 0, 2.45)]

    def high(p):
        w, h, r = 1.7, 3.3, .85
        p.ring([(0, .16), (0, -.05), (.06, -.05), (.07, -.075), (.17, -.075), (.185, -.1), (.24, -.1), (.255, 0)], "white", w, h, "round", 36)
        fan(p, r, h - r, .05, "white", 9)
        for s in (-1, 1):
            panel(p, s * .008, s * r, .02, h - r - .03, .05, "paint", 3, .11)
            p.box(s * r, s * (r + .29), -.125, 0, h - r - .1, h - r + .04, "white")
            p.box(s * r, s * (r + .28), -.115, 0, 0, .3, "white")
            p.turned([(0, 0), (.04, .015), (.04, .05), (0, .07)], "brass", 16, s * .1, .03, 1.02)
        p.prism([(-.12, h - .05), (.12, h - .05), (.17, h + .36), (-.17, h + .36)], -.16, 0, "white")

    def low(p):
        w, h, r = 1.7, 3.3, .85
        p.ring([(0, .1), (0, -.055), (.235, -.095), (.255, 0)], "trim", w, h, "round", 10)
        p.prism(half_disc(r, h - r, 10), .055, .1, "trim", back=False, sides=False)
        p.box(-r, r, .055, .1, 0, h - r, "joinery", skip="klrtb")
        p.prism([(-.12, h - .05), (.12, h - .05), (.17, h + .36), (-.17, h + .36)], -.16, 0, "trim", back=False)


@part("door-plain", kind="door", style="any", opening=[1.0, 2.2, "flat"], width=1.35, sill=0, top=.2)
class PlainDoor:
    """Boarded back door."""
    card = [("joinery", -.5, .5, 0, 2.2), ("plain", -.64, .64, 2.2, 2.34), ("plain", -.64, -.5, 0, 2.2), ("plain", .5, .64, 0, 2.2)]

    def high(p):
        w, h = 1.0, 2.2
        p.ring(TIMBER, "teak", w, h)
        for i in range(6):
            x = -w / 2 + w * i / 6
            p.box(x + .004, x + w / 6 - .004, .05, .09, .01, h, "paint")
        for z in (.25, h / 2, h - .35):
            hinge(p, -w / 2, z, .05, 1, .6)
        p.box(w / 2 - .14, w / 2 - .06, .035, .05, 1.0, 1.18, "iron")
        p.tube([(w / 2 - .1, .01, 1.06), (w / 2 - .1, .01, 1.12)], .025, "iron", 10)

    def low(p):
        w, h = 1.0, 2.2
        p.ring([(0, .1), (0, -.035), (.125, -.06), (.13, 0)], "plain", w, h)
        p.box(-w / 2, w / 2, .05, .1, 0, h, "joinery", skip="klrtb")


# --- shops -------------------------------------------------------------------------------------
@part("shop-open", detail=.9, kind="shop", style="any", opening=[2.3, 2.6, "flat"], width=2.75, sill=0, top=.25, deep=.55)
class ShopOpen:
    """Open shop: a panelled counter, and goods on shelves."""
    card = [("plain", -1.3, 1.3, .86, 2.75), ("joinery", -1.15, 1.15, 0, .86), ("plain", -1.3, -1.15, 0, .86), ("plain", 1.15, 1.3, 0, .86)]
    def high(p):
        r, w, h, sill, deep = random.Random(4), 2.3, 2.6, .86, .55
        p.ring([(0, deep), (0, -.05), (.06, -.05), (.06, -.08), (.15, -.08), (.15, 0)], "teak", w, h)
        p.box(-w / 2, w / 2, .06, .09, 0, sill, "paint")
        for i in range(4):
            panel(p, -w / 2 + w * i / 4 + .01, -w / 2 + w * (i + 1) / 4 - .01, .02, sill - .02, .01, "paint", 1, .07)
        p.box(-w / 2, w / 2, -.12, deep, sill - .02, sill + .04, "teak")
        p.box(-w / 2, w / 2, deep, deep + .02, sill, h, "teak")
        for z in (1.38, 1.8, 2.2):
            p.box(-w / 2, w / 2, deep - .3, deep, z, z + .035, "teak")
        for z, y, tall in ((sill + .04, deep - .1, .4), (1.415, deep - .15, .3), (1.835, deep - .15, .28), (2.235, deep - .15, .27)):
            x = -w / 2 + .14
            while x < w / 2 - .12:
                kind, k = r.choice(("jar", "jar", "box", "bowl", "cloth")), r.uniform(.8, 1.0)
                if kind == "jar":
                    s = tall / .33 * k
                    p.turned([(.0, 0), (.07, 0), (.115 * k, .09 * s), (.105 * k, .18 * s), (.055, .25 * s), (.07, .29 * s), (0, .29 * s)], r.choice(("clay", "brass", "white", "enamel")), 20, x, y, z)
                elif kind == "box":
                    p.box(x - .1, x + .1, y - .1, y + .1, z, z + tall * .7 * k, r.choice(("teak", "enamel", "clay")))
                elif kind == "bowl":
                    for j in range(3):
                        p.turned([(.0, 0), (.05, 0), (.13, .07), (.12, .075), (0, .03)], r.choice(("brass", "enamel", "clay")), 20, x, y, z + j * .045)
                else:
                    for j in range(4):
                        p.box(x - .12, x + .12, y - .11, y + .11, z + j * .05, z + j * .05 + .045, r.choice(("red cloth", "blue cloth", "enamel", "gold cloth")))
                x += r.uniform(.24, .32)

    def low(p):
        w, h, sill, deep = 2.3, 2.6, .86, .55
        p.ring([(0, deep), (0, -.055), (.145, -.08), (.15, 0)], "plain", w, h)
        p.box(-w / 2, w / 2, .012, .1, 0, sill - .02, "joinery", skip="klrtb")
        p.box(-w / 2, w / 2, -.12, deep, sill - .02, sill + .04, "plain", skip="kb")
        p.box(-w / 2, w / 2, deep - .22, deep, sill + .04, h, "plain", skip="klrtb")


@part("shop-planks", detail=.7, kind="shop", style="any", opening=[2.3, 2.6, "flat"], width=2.75, sill=0, top=.25)
class ShopPlanks:
    """Shop closed for the day behind numbered planks, as in Pettah."""
    card = [("joinery", -1.15, 1.15, 0, 2.6), ("plain", -1.3, 1.3, 2.6, 2.75), ("plain", -1.3, -1.15, 0, 2.6), ("plain", 1.15, 1.3, 0, 2.6)]

    def high(p):
        r, w, h = random.Random(8), 2.3, 2.6
        p.ring([(0, .14), (0, -.05), (.06, -.05), (.06, -.08), (.15, -.08), (.15, 0)], "teak", w, h)
        for i in range(11):
            x, back = -w / 2 + w * i / 11, r.uniform(0, .008)
            p.box(x + .004, x + w / 11 - .004, .04 + back, .08, .06, h - .06, "paint")
            p.box(x + w / 22 - .02, x + w / 22 + .02, .038 + back, .04 + back, 1.95, 2.02, "enamel")
        p.box(-w / 2, w / 2, .0, .12, 0, .06, "teak")
        p.box(-w / 2, w / 2, .0, .12, h - .06, h, "teak")
        p.box(-w / 2, w / 2, .02, .04, 1.18, 1.24, "iron")
        p.box(-.05, .05, .0, .04, 1.13, 1.29, "iron")
        p.turned([(0, 0), (.035, 0), (.035, .055), (0, .06)], "brass", 14, 0, -.01, 1.07)

    def low(p):
        w, h = 2.3, 2.6
        p.ring([(0, .1), (0, -.055), (.145, -.08), (.15, 0)], "plain", w, h)
        p.box(-w / 2, w / 2, .042, .1, 0, h, "joinery", skip="klrtb")


# --- columns: `stretch` is the zone of the shaft that gives way when a column must be taller --------------------
def column_card(r, h):
    return [("trim", -r, r, 0, h)]


@part("column-stout", detail=.45, kind="column", style="dutch", height=2.8, radius=.3, stretch=[.4, 2.3], round=True)
class Stout:
    """Low, thick Dutch verandah column in limewashed brick."""
    card = column_card(.36, 2.8)

    def high(p):
        h = 2.8
        p.box(-.36, .36, -.36, .36, 0, .15, "white")
        p.turned([(.34, .15), (.365, .2), (.365, .25), (.34, .29), (.3, .31), (.295, h * .4), (.255, h - .42), (.255, h - .37), (.29, h - .35), (.29, h - .3), (.255, h - .28),
                  (.26, h - .22), (.33, h - .13), (.34, h - .1)], "white", 48)
        p.box(-.36, .36, -.36, .36, h - .1, h, "white")

    def low(p):
        h = 2.8
        p.box(-.36, .36, -.36, .36, 0, .15, "trim", skip="b")
        p.turned([(.36, .15), (.36, .26), (.3, .32), (.26, h - .36), (.265, h - .24), (.34, h - .1)], "trim", 10, start=TAU / 20)
        p.box(-.36, .36, -.36, .36, h - .1, h, "trim", skip="t")


@part("column-square", detail=.45, kind="column", style="dutch", height=2.8, radius=.27, stretch=[.5, 2.3])
class Square:
    """Square plastered pillar, as at the Dutch Hospital."""
    card = column_card(.32, 2.8)

    def high(p):
        h = 2.8
        p.box(-.33, .33, -.33, .33, 0, .38, "white")
        p.box(-.3, .3, -.3, .3, .38, .43, "white")
        p.box(-.26, .26, -.26, .26, .43, h, "white")
        for a, z0, z1 in ((.3, h - .3, h - .24), (.29, h - .1, h - .05), (.33, h - .05, h)):
            p.box(-a, a, -a, a, z0, z1, "white")

    def low(p):
        h = 2.8
        p.box(-.33, .33, -.33, .33, 0, .4, "trim", skip="b")
        p.box(-.262, .262, -.262, .262, .4, h - .1, "trim", skip="tb")
        p.box(-.33, .33, -.33, .33, h - .1, h, "trim", skip="t")


@part("column-tuscan", detail=.4, kind="column", style="any", height=4.2, radius=.3, stretch=[.5, 3.7], round=True)
class Tuscan:
    """Plain classical column, seven diameters high; stretched it serves two storeys, as at the Dutch Museum."""
    card = column_card(.4, 4.2)

    def high(p):
        h = 4.2
        p.box(-.42, .42, -.42, .42, 0, .15, "white")
        p.turned([(.4, .15), (.42, .2), (.42, .26), (.39, .31), (.335, .325), (.335, .36), (.305, .39), (.3, h * .34), (.285, h * .6), (.25, h - .44), (.28, h - .42), (.28, h - .38), (.25, h - .36),
                  (.255, h - .25), (.28, h - .24), (.28, h - .22), (.35, h - .13), (.36, h - .12)], "white", 56)
        p.box(-.38, .38, -.38, .38, h - .12, h, "white")

    def low(p):
        h = 4.2
        p.box(-.42, .42, -.42, .42, 0, .15, "trim", skip="b")
        p.turned([(.415, .15), (.41, .28), (.305, .4), (.255, h - .4), (.36, h - .12)], "trim", 10, start=TAU / 20)
        p.box(-.38, .38, -.38, .38, h - .12, h, "trim", skip="t")


@part("column-ionic", detail=.55, kind="column", style="british", height=5.4, radius=.32, stretch=[.6, 4.7], round=True)
class Ionic:
    """Fluted column with scrolled capital, nine diameters high, for porticoes."""
    card = column_card(.44, 5.4)

    def high(p):
        h = 5.4
        p.box(-.45, .45, -.45, .45, 0, .13, "white")
        p.turned([(.42, .13), (.45, .18), (.45, .22), (.42, .27), (.37, .285), (.36, .32), (.37, .345), (.4, .38), (.4, .41), (.37, .44), (.34, .45), (.34, .48), (.32, .52)], "white", 60)
        p.turned([(.32, .52), (.318, h * .35), (.3, h * .65), (.27, h - .46)], "white", flutes=20, cut=.03)
        p.turned([(.275, h - .46), (.3, h - .44), (.3, h - .41), (.275, h - .39), (.28, h - .33), (.35, h - .25), (.35, h - .2)], "white", 60)
        for y in (-.3, .3):
            face = 1 if y > 0 else -1
            for s in (-1, 1):
                x, z = s * .33, h - .3
                p.tube([(x, y - face * .28, z), (x, y + face * .02, z)], .15, "white", 36)
                p.tube([(x + s * -.145 * (1 - k / 46) * math.cos(k * .42), y + face * .025, z + .145 * (1 - k / 46) * math.sin(k * .42 + .4)) for k in range(42)], [.02 * (1 - k / 60) for k in range(42)], "white", 8)
            p.box(-.33, .33, min(y, y - face * .1), max(y, y - face * .1), h - .25, h - .15, "white")
        for k in range(20):
            a = TAU * k / 20
            p.turned([(0, 0), (.035, .02), (.038, .06), (0, .1)], "white", 10, .31 * math.cos(a), .31 * math.sin(a), h - .34)
        p.box(-.4, .4, -.38, .38, h - .15, h - .1, "white")
        p.box(-.44, .44, -.42, .42, h - .1, h, "white")

    def low(p):
        h = 5.4
        p.box(-.45, .45, -.45, .45, 0, .13, "trim", skip="b")
        p.turned([(.44, .13), (.43, .27), (.39, .42), (.32, .53), (.316, h * .35), (.27, h - .46), (.3, h - .3)], "trim", 12, start=TAU / 24)
        eight = [(.15 * math.cos(TAU * i / 8 + TAU / 16), .15 * math.sin(TAU * i / 8 + TAU / 16)) for i in range(8)]
        for s in (-1, 1):
            p.prism([(s * .33 + x, h - .3 + z) for x, z in eight], -.325, .325, "trim")
        p.box(-.33, .33, -.32, .32, h - .32, h - .12, "trim", skip="tlr")
        p.box(-.44, .44, -.42, .42, h - .12, h, "trim", skip="t")


@part("column-post", kind="column", style="british", height=2.7, radius=.08, stretch=[.35, 1.9])
class Post:
    """Timber verandah post with chamfered shaft and curved brackets."""
    card = [("joinery", -.09, .09, 0, 2.7), ("joinery", -.5, .5, 2.2, 2.7)]

    def high(p):
        h = 2.7
        p.box(-.17, .17, -.17, .17, 0, .22, "stone")
        p.box(-.085, .085, -.085, .085, .22, h, "paint")
        for z in (.26, h - .78):
            p.box(-.11, .11, -.11, .11, z, z + .07, "paint")
        for s in (-1, 1):
            curve = [(s * (.085 + .42 * (1 - math.cos(math.pi / 2 * i / 12))), h - .55 + .5 * math.sin(math.pi / 2 * i / 12)) for i in range(13)]
            back = [(s * (.085 + .42 * (1 - math.cos(math.pi / 2 * i / 12)) - s * 0), h - .55 + .5 * math.sin(math.pi / 2 * i / 12) + .07 + .02 * i / 12) for i in range(12, -1, -1)]
            p.prism(curve + [(x, min(z, h)) for x, z in back], -.035, .035, "paint")
            p.tube([(s * .24, -.03, h - .14), (s * .24, .03, h - .14)], .07, "paint", 24)
        p.box(-.52, .52, -.06, .06, h - .05, h, "paint")

    def low(p):
        h = 2.7
        p.box(-.17, .17, -.17, .17, 0, .22, "plain", skip="b")
        p.box(-.088, .088, -.088, .088, .22, h, "joinery", skip="tb")
        for s in (-1, 1):
            p.prism([(s * .085, h - .56), (s * .22, h - .23), (s * .52, h - .04), (s * .52, h), (s * .085, h)], -.036, .036, "joinery")


# --- ornaments ------------------------------------------------------------------------------------
@part("urn", kind="ornament", height=1.0)
class Urn:
    """Covered urn for parapets and gables."""
    card = [("trim", -.24, .24, 0, 1.0)]

    def high(p):
        p.box(-.2, .2, -.2, .2, 0, .12, "white")
        p.turned([(.13, .12), (.15, .16), (.08, .22), (.08, .27), (.12, .3), (.24, .42), (.26, .56), (.24, .66), (.2, .69), (.27, .73), (.27, .77), (.2, .8), (.13, .86), (.05, .9), (.06, .95), (0, 1.0)], "white", 40)
        for k in range(16):
            a = TAU * k / 16
            p.tube([(.13 * math.cos(a), .13 * math.sin(a), .31), (.24 * math.cos(a), .24 * math.sin(a), .43), (.262 * math.cos(a), .262 * math.sin(a), .56)], .018, "white", 6)

    def low(p):
        p.box(-.2, .2, -.2, .2, 0, .12, "trim", skip="b")
        p.turned([(.15, .12), (.08, .24), (.26, .45), (.25, .66), (.27, .75), (.13, .86), (.04, .98)], "trim", 8)


@part("ball", kind="ornament", height=.7)
class Ball:
    """Ball finial."""
    card = [("trim", -.2, .2, 0, .7)]

    def high(p):
        p.box(-.17, .17, -.17, .17, 0, .1, "white")
        p.turned([(.1, .1), (.11, .14), (.07, .18), (.08, .21)] + [(.21 * math.sin(a), .4 - .21 * math.cos(a)) for a in [.4 + (math.pi - .75) * i / 14 for i in range(15)]] + [(.04, .62), (0, .7)], "white", 40)

    def low(p):
        p.box(-.17, .17, -.17, .17, 0, .1, "trim", skip="b")
        p.turned([(.1, .1), (.08, .21), (.19, .31), (.21, .4), (.17, .52), (.03, .66)], "trim", 8)


@part("scroll", kind="ornament", height=.6)
class Scroll:
    """Volute for the shoulders of a scrolled gable."""
    card = [("trim", -.3, .3, 0, .6)]

    def high(p):
        p.tube([(0, 0, .3), (0, -.12, .3)][::-1], .3, "white", 48)
        p.tube([(-.27 * (1 - k / 52) * math.cos(k * .36), -.13, .3 + .27 * (1 - k / 52) * math.sin(k * .36)) for k in range(48)], [.034 * (1 - k / 70) for k in range(48)], "white", 8)

    def low(p):
        p.prism(circle(.3, 12, 0, .3), -.145, 0, "trim", back=False)


@part("oculus", kind="ornament", opening=[.7, .7, "circle"], height=1.1)
class Oculus:
    """Round window for a gable."""
    card = [("trim", -.5, .5, 0, 1.0)]

    def high(p):
        c = .5
        p.prism(circle(.5, 48, 0, c), -.06, 0, "white", [circle(.35, 48, 0, c)], back=False)
        p.prism(circle(.44, 48, 0, c), -.09, -.05, "white", [circle(.37, 48, 0, c)], back=False)
        p.prism(circle(.37, 40, 0, c), .07, .08, "dark", back=False, sides=False)
        for k in range(4):
            a = math.pi * k / 4 + math.pi / 8
            p.tube([(.35 * math.cos(a), .03, c + .35 * math.sin(a)), (-.35 * math.cos(a), .03, c - .35 * math.sin(a))], .018, "white", 8)
        p.tube([(.06 * math.cos(TAU * i / 20), .02, c + .06 * math.sin(TAU * i / 20)) for i in range(20)], .018, "white", 8, closed=True)

    def low(p):
        p.prism(circle(.5, 14, 0, .5), -.07, 0, "trim", [circle(.36, 14, 0, .5)], back=False)
        p.prism(circle(.36, 14, 0, .5), .02, .1, "trim", back=False, sides=False)


@part("hatch", kind="ornament", opening=[1.0, 1.4, "flat"], height=1.6)
class Hatch:
    """Loft door with a hoist beam, for a merchant's gable."""
    card = [("joinery", -.5, .5, 0, 1.4), ("plain", -.63, .63, 1.4, 1.75), ("plain", -.63, -.5, 0, 1.4), ("plain", .5, .63, 0, 1.4)]

    def high(p):
        w, h = 1.0, 1.4
        p.ring(TIMBER, "teak", w, h)
        for s in (-1, 1):
            panel(p, s * .008, s * w / 2, .01, h, .04, "paint")
            for z in (.2, h - .25):
                hinge(p, s * w / 2, z, .04, -s, .32)
        p.box(-.08, .08, -.95, .1, h + .2, h + .38, "teak")
        p.tube([(0, -.8, h + .2), (0, -.8, h + .1)], .014, "iron", 8)
        p.tube([(-.04, -.8, h - .0), (.04, -.8, h - .0)], .1, "iron", 24)
        p.box(-w / 2 - .18, w / 2 + .18, -.12, .1, -.08, 0, "white")

    def low(p):
        w, h = 1.0, 1.4
        p.ring([(0, .1), (0, -.035), (.125, -.06), (.13, 0)], "plain", w, h)
        p.box(-w / 2, w / 2, .045, .1, 0, h, "joinery", skip="klrtb")
        p.box(-.08, .08, -.95, 0, h + .2, h + .38, "plain", skip="k")
        p.prism([(-.045, h - .1), (.045, h - .1), (.045, h + .1), (-.045, h + .1)], -.9, -.7, "plain")
        p.box(-w / 2 - .18, w / 2 + .18, -.12, .1, -.08, 0, "trim", skip="k")


@part("clock", detail=.7, kind="ornament", height=2.0)
class Clock:
    """Clock face, two metres across."""
    card = [("plain", -1.0, 1.0, 0, 2.0)]

    def high(p):
        c = 1.0
        p.prism(circle(1.0, 64, 0, c), -.08, 0, "white", [circle(.82, 64, 0, c)], back=False)
        p.prism(circle(.94, 64, 0, c), -.12, -.06, "white", [circle(.86, 64, 0, c)], back=False)
        p.prism(circle(.83, 64, 0, c), -.04, 0, "enamel", back=False, sides=False)
        for k in range(12):
            a = TAU * k / 12
            x, z = math.sin(a), math.cos(a)
            q = lambda r, t: (r * x + t * z, c + r * z - t * x)
            wide = .032 if k % 3 else .05
            p.prism([q(.6, -wide), q(.6, wide), q(.75, wide), q(.75, -wide)], -.05, -.04, "iron", back=False)
        for r in (.55, .79):
            p.prism(circle(r + .008, 64, 0, c), -.045, -.04, "iron", [circle(r - .008, 64, 0, c)], back=False)
        for a, long, wide in ((-.98, .44, .05), (1.05, .68, .034)):
            x, z = math.sin(a), math.cos(a)
            q = lambda r, t: (r * x + t * z, c + r * z - t * x)
            p.prism([q(-.12, -wide), q(-.12, wide), q(long * .7, wide), q(long, 0), q(long * .7, -wide)], -.065, -.055, "iron", back=False)
        p.prism(circle(.06, 24, 0, c), -.08, -.05, "brass", back=False)

    def low(p):
        p.prism(circle(1.0, 16, 0, 1.0), -.1, 0, "trim", [circle(.84, 16, 0, 1.0)], back=False)
        p.prism(circle(.84, 16, 0, 1.0), -.042, 0, "plain", back=False, sides=False)


@part("cupola", detail=.35, kind="ornament", height=6.4, radius=1.6)
class Cupola:
    """Open belfry with eight columns and a copper dome, two and a half metres across."""
    card = [("plain", -1.6, 1.6, 0, 6.4)]

    def high(p):
        p.turned([(1.55, 0), (1.55, .35), (1.45, .4), (1.45, .55), (1.3, .6), (0, .6)], "white", 64)
        p.turned([(.72, .6), (.72, 2.9)], "white", 48)
        for k in range(8):
            a = TAU * k / 8
            x, y = 1.12 * math.cos(a), 1.12 * math.sin(a)
            p.turned([(.17, .6), (.17, .7), (.14, .74), (.115, .8), (.1, 2.6), (.13, 2.66), (.16, 2.72), (.17, 2.8)], "white", 24, x, y)
            b = a + TAU / 16
            p.at(.72 * math.cos(b), .72 * math.sin(b), 0, math.degrees(b) + 90)
            p.prism(arch(.38, 1.75, 16, 0, .75), -.02, .02, "dark", back=False)
            p.ring([(0, 0), (0, -.05), (.05, -.05), (.05, 0)], "white", .38, 1.75, "round", 16)
            p.at()
        p.turned([(1.0, 2.8), (1.32, 2.8), (1.32, 3.0), (1.36, 3.06), (1.36, 3.12), (1.55, 3.26), (1.58, 3.36), (1.45, 3.42), (0, 3.42)], "white", 64)
        dome = [(1.3 * math.cos(t), 3.42 + 1.45 * math.sin(t)) for t in [math.pi / 2 * i / 18 for i in range(18)]]
        p.turned([(1.36, 3.42), *dome[1:], (.22, 4.86), (.22, 5.0)], "lead", 64)
        for k in range(16):
            a = TAU * k / 16
            p.tube([(r * math.cos(a) * 1.005, r * math.sin(a) * 1.005, z) for r, z in dome[:-1]], .024, "lead", 6)
        p.turned([(.26, 4.86), (.28, 4.95), (.2, 5.02), (.2, 5.4), (.27, 5.46), (.16, 5.6), (.06, 5.72), (.1, 5.82), (.1, 5.88), (.03, 5.96), (.02, 6.38), (0, 6.4)], "brass", 24)

    def low(p):
        p.turned([(1.55, 0), (1.55, .36), (1.38, .58), (.72, .6), (.72, 2.8), (1.32, 2.82), (1.36, 3.12), (1.57, 3.3), (1.45, 3.42)], "plain", 16, start=TAU / 32)
        for k in range(8):
            a = TAU * k / 8
            p.turned([(.15, .6), (.11, .82), (.1, 2.62), (.165, 2.8)], "plain", 5, 1.12 * math.cos(a), 1.12 * math.sin(a), start=a)
        p.turned([(1.36, 3.42), (1.26, 3.85), (1.0, 4.36), (.6, 4.72), (.22, 4.9), (.2, 5.4)], "plain", 16, start=TAU / 32)
        p.turned([(.26, 5.4), (.06, 5.75), (.09, 5.86), (.015, 6.38)], "plain", 5)


@part("vent", detail=.45, kind="ornament", height=2.0, radius=1.0)
class Vent:
    """Louvred roof ventilator with its own small tiled roof."""
    card = [("plain", -1.0, 1.0, .1, 2.0)]

    def high(p):
        for turn in (0, 90, 180, 270):
            p.at(0, 0, 0, turn)
            louvres(p, -.62, .62, 0, 1.05, -.66, "paint", rail=.09, middle=False, pitch=.09)
            p.box(-.7, -.6, -.7, -.6, 0, 1.08, "white")
            a, b, z0, z1 = 1.0, .04, 1.02, 1.85
            v = [(-a, -a, z0), (a, -a, z0), (b, -b, z1), (-b, -b, z1)]
            p.add(v, [((0, 1, 2, 3), [(-a, 0), (a, 0), (b, 1.27), (-b, 1.27)])], "tile")
            p.box(-a, a, -a, -a + .04, z0 - .09, z0, "white")
            p.tube([(-a, -a, z0 + .02), (-b, -b, z1 + .02)], .06, "tile", 10)
        p.at()
        p.box(-.98, .98, -.98, .98, 1.0, 1.02, "white")
        p.turned([(.1, 1.82), (.1, 1.88), (.05, 1.9), (.07, 1.95), (0, 2.0)], "white", 16)

    def low(p):
        p.box(-.67, .67, -.67, .67, 0, 1.0, "joinery", skip="tb")
        a, z0, z1 = 1.0, .95, 1.9
        v = [(-a, -a, z0), (a, -a, z0), (a, a, z0), (-a, a, z0), (0, 0, z1)]
        p.add(v, [((i, (i + 1) % 4, 4), [(-a, 0), (a, 0), (0, 1.3)]) for i in range(4)] + [((3, 2, 1, 0), [(0, 0), (2, 0), (2, 2), (0, 2)])], "plain")


@part("lamp", kind="ornament", height=.9)
class Lamp:
    """Wall lantern on an iron bracket."""
    card = [("plain", -.16, .16, 0, .9)]

    def high(p):
        p.box(-.05, .05, -.02, 0, .15, .75, "iron")
        p.tube([(0, 0, .3), (0, -.18, .34), (0, -.36, .5), (0, -.42, .7), (0, -.42, .82)], .016, "iron", 8)
        p.at(0, -.42, 0)
        for z0, z1, a, b in ((.36, .7, .09, .13),):
            for turn in range(4):
                p.at(0, -.42, 0, turn * 90)
                p.add([(-a, -a, z0), (a, -a, z0), (b, -b, z1), (-b, -b, z1)], [((0, 1, 2, 3), [(0, 0), (1, 0), (1, 1), (0, 1)])], "glow")
                p.tube([(-a, -a, z0), (-b, -b, z1)], .01, "iron", 6)
                p.add([(-.15, -.15, z1), (.15, -.15, z1), (.02, -.02, z1 + .14), (-.02, -.02, z1 + .14)], [((0, 1, 2, 3), [(0, 0), (1, 0), (1, 1), (0, 1)])], "iron")
        p.at()

    def low(p):
        p.box(-.05, .05, -.02, 0, .15, .75, "plain", skip="k")
        p.box(-.016, .016, -.42, 0, .8, .83, "plain", skip="k")
        for turn in range(4):
            p.at(0, -.42, 0, turn * 90)
            p.add([(-.09, -.09, .36), (.09, -.09, .36), (.13, -.13, .7), (-.13, -.13, .7), (0, 0, .85)], [((0, 1, 2, 3), [(0, 0), (.2, 0), (.2, .34), (0, .34)]), ((3, 2, 4), [(0, 0), (.3, 0), (.15, .2)])], "plain")
        p.at()


@part("relief", detail=.8, kind="ornament", height=1.3)
class Relief:
    """Plaster wreath and palms for a pediment or a parapet."""
    card = [("trim", -1.5, 1.5, 0, 1.3)]

    def high(p):
        c = .65
        p.prism(circle(.5, 48, 0, c), -.05, 0, "white", back=False)
        for k in range(22):
            a = TAU * k / 22
            p.tube([(.5 * math.cos(a), -.05, c + .5 * math.sin(a)), (.52 * math.cos(a + .2), -.1, c + .52 * math.sin(a + .2)), (.6 * math.cos(a + .34), -.05, c + .6 * math.sin(a + .34))], [.05, .07, .01], "white", 8)
        p.prism(circle(.34, 40, 0, c), -.09, -.04, "white", back=False)
        for k in range(8):
            a = TAU * k / 8
            p.tube([(0, -.09, c), (.18 * math.cos(a), -.12, c + .18 * math.sin(a)), (.29 * math.cos(a), -.09, c + .29 * math.sin(a))], [.02, .06, .015], "white", 8)
        for s in (-1, 1):
            p.tube([(s * .5, -.03, .28), (s * 1.0, -.05, .3), (s * 1.45, -.03, .5)], [.04, .03, .01], "white", 8)
            for k in range(9):
                t = k / 9
                x, z = s * (.62 + .8 * t), .29 + .16 * t * t
                p.tube([(x, -.03, z), (x + s * .1, -.07, z + .16 * (1 - t * .5)), (x + s * .16, -.02, z + .32 * (1 - t * .5))], [.015, .04, .008], "white", 6)

    def low(p):
        p.prism(circle(.6, 12, 0, .65), -.07, 0, "trim", back=False)
        for s in (-1, 1):
            p.prism([(s * .5, .2), (s * 1.48, .42), (s * 1.4, .75), (s * .5, .75)], -.03, 0, "trim", back=False, sides=False)

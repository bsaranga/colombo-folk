"""Parts for grand Victorian buildings, sheds and stations. Made like those in parts.py, but they have a
picture of their own, so that a town without any of them does not load it.
"""
import math

from parts import column_card, louvres, panes, part
from shapes import TAU, arch, circle

SHEET = dict(sheet="grand")


def voussoirs(p, r, z, deep, wide, count, material, y=-.05):
    """Arch stones around (0, z), with a gap between them."""
    for k in range(count):
        a, b = math.pi * (k + .03) / count, math.pi * (k + .97) / count
        q = lambda u, s: (s * math.cos(u), z + s * math.sin(u))
        middle = (a + b) / 2
        p.prism([q(a, r), q(a, r + wide), q(middle, r + wide), q(b, r + wide), q(b, r), q(middle, r)], y - (.035 if k == count // 2 else 0), deep, material)


@part("dormer", kind="ornament", height=3.0, free=True, **SHEET)
class Dormer:
    """Dormer for a steep slate roof: a sash window under a small pediment. Its back disappears in the roof."""
    card = [("trim", -.85, .85, 0, 2.3), ("trim", -.5, .5, 2.3, 2.85)]

    def high(p):
        p.prism([(-.8, 0), (.8, 0), (.8, 2.25), (-.8, 2.25)], 0, .1, "white", [[(x, z + .35) for x, z in arch(.95, 1.75, 24)]], back=False)
        p.at(0, 0, .35)
        p.ring([(0, .1), (0, -.02), (.03, -.05), (.1, -.05), (.12, 0)], "white", .95, 1.75, "round", 24, foot=False)
        p.prism(arch(.95, 1.75, 24), .09, .1, "glass", back=False, sides=False)
        for x in (-.44, 0, .44):
            p.box(x - .022, x + .022, .04, .09, 0, 1.28 if x else 1.72, "white")
        for z in (.03, .62, 1.24):
            p.box(-.46, .46, .035, .09, z - .03, z + .03, "white")
        p.at()
        for s in (-1, 1):                                 # pilasters with brackets
            p.box(s * .6, s * .8, -.07, 0, .25, 2.0, "white")
            p.box(s * .57, s * .83, -.1, 0, 2.0, 2.1, "white")
            p.prism([(s * .8, .25), (s * 1.0, .25), (s * .98, .5), (s * .86, .8), (s * .8, 1.3)], .0, .1, "white")
        p.box(-.95, .95, -.13, .1, .12, .25, "white")
        p.extrude([(.0, 2.1), (.06, 2.14), (.08, 2.22), (.18, 2.27), (.18, 2.33), (0, 2.34)], -.95, .95, "white", ends=True)
        p.prism([(-.9, 2.33), (.9, 2.33), (0, 2.85)], -.02, .1, "white")
        for s in (-1, 1):
            p.prism([(s * 1.02, 2.33), (0, 2.93), (0, 3.0), (s * 1.06, 2.4)], -.2, .1, "white")
        p.prism(circle(.13, 24, 0, 2.52), -.06, 0, "white", back=False)

    def low(p):
        p.box(-.8, .8, -.05, 1.9, 0, 2.3, "trim", skip="kbt")
        p.prism(arch(.95, 1.75, 6, 0, .35), -.056, -.05, "plain", back=False, sides=False)
        p.extrude([(.05, 2.1), (.18, 2.28), (.18, 2.36), (.05, 2.36)], -.95, .95, "trim")
        p.prism([(-.95, 2.34), (.95, 2.34), (0, 2.9)], -.1, 2.0, "trim", back=False, sides=False)
        for s in (-1, 1):
            v = [(s * 1.06, -.2, 2.33), (s * 1.06, 2.0, 2.33), (0, 2.0, 2.98), (0, -.2, 2.98)]
            f = (0, 1, 2, 3) if s > 0 else (3, 2, 1, 0)
            p.add(v, [(f, [((0, 0), (2.2, 0), (2.2, 1.24), (0, 1.24))[i] for i in f])], "roof")


@part("window-venetian", kind="window", style="british", opening=[3.0, 2.5, "flat"], width=3.5, sill=.6, top=1.35, free=True, **SHEET)
class Venetian:
    """Arched window between two narrow ones, with little columns and a balustrade: for the best floor of a grand front."""
    card = [("trim", -1.7, 1.7, -.1, 2.62), ("trim", -1.0, 1.0, 2.62, 2.95), ("trim", -.85, .85, 2.95, 3.25), ("trim", -.55, .55, 3.25, 3.52)]

    def high(p):
        w, h, r = 1.25, 2.35, .625                        # the middle light; its arch springs from h
        outline = [(-1.5, 0), (1.5, 0), (1.5, h), (r + .0, h), *[(r * math.cos(math.pi * i / 24), h + r * math.sin(math.pi * i / 24)) for i in range(25)], (-1.5, h)]
        p.prism([(-1.7, -.0), (1.7, -.0), (1.7, h + .3), (1.05, h + .3), *[(1.05 * math.cos(math.pi * i / 24), h + .28 + 1.05 * math.sin(math.pi * i / 24)) for i in range(25)], (-1.7, h + .3)], -.04, .0, "white",
                [[(-1.5, .0), (-.85, .0), (-.85, h - .02), (-1.5, h - .02)][::-1], arch(w, h + r, 28), [(.85, 0), (1.5, 0), (1.5, h - .02), (.85, h - .02)][::-1]], back=False)
        voussoirs(p, r + .08, h, 0, .24, 11, "white", -.09)
        for s in (-1, 1):
            p.at(s * 1.175, 0, 0)
            panes(p, -.33, .33, .02, h - .04, .1, "paint", 2, 4)
            p.at()
            for x in (.735, 1.6):                         # columns between and beside the lights
                p.box(s * x - .13, s * x + .13, -.22, 0, 0, .14, "white")
                p.turned([(.115, .14), (.12, .2), (.09, .25), (.085, .9), (.07, h - .3), (.085, h - .28), (.085, h - .24), (.07, h - .22), (.12, h - .1)], "white", 28, s * x, -.11)
                p.box(s * x - .13, s * x + .13, -.24, 0, h - .1, h - .02, "white")
            p.extrude([(.04, h - .02), (.2, h + .02), (.2, h + .08), (.27, h + .15), (.27, h + .2), (0, h + .22)], *sorted((s * .64, s * 1.72)), "white", ends=True)
        panes(p, -r, r, .02, h, .1, "paint", 3, 4)
        p.prism(arch(w, r + .001, 28, 0, h), .135, .14, "glass", back=False, sides=False)
        for k in range(1, 6):
            a = math.pi * k / 6
            p.tube([(.16 * math.cos(a), .11, h + .16 * math.sin(a)), (r * math.cos(a), .11, h + r * math.sin(a))], .018, "paint", 6)
        p.tube([(.17 * math.cos(math.pi * i / 12), .11, h + .17 * math.sin(math.pi * i / 12)) for i in range(13)], .02, "paint", 6)
        p.box(-1.78, 1.78, -.34, 0, -.1, 0, "white")      # the sill, on brackets, and a balustrade
        for x in (-1.5, -.55, .55, 1.5):
            p.prism([(x - .09, -.1), (x + .09, -.1), (x + .07, -.34), (x - .07, -.34)], -.24, 0, "white")
        for x in [-1.6 + 3.2 * i / 16 for i in range(17)]:
            p.turned([(.05, 0), (.05, .05), (.03, .08), (.055, .2), (.03, .4), (.045, .44), (.045, .48)], "white", 14, x, -.27)
        p.box(-1.76, 1.76, -.33, -.21, .48, .57, "white")

    def low(p):
        h, r = 2.35, .625
        p.box(-1.7, 1.7, -.09, .0, -.0, h + .28, "trim", skip="kb")
        p.prism([(1.05 * math.cos(math.pi * i / 8), h + .24 + 1.05 * math.sin(math.pi * i / 8)) for i in range(9)], -.085, 0, "trim", back=False)
        for s in (-1, 1):
            p.box(s * .85, s * 1.5, -.095, -.09, .0, h - .04, "joinery", skip="klrtb")
        p.prism(arch(1.25, h + r, 8), -.1, -.09, "joinery", back=False, sides=False)
        p.box(-1.76, 1.76, -.33, 0, -.12, .57, "trim", skip="kb")


@part("window-iron", kind="window", style="any", opening=[2.3, 3.3, "round"], width=2.9, sill=1.1, top=.35, **SHEET)
class Iron:
    """Large round-headed window with many small panes in iron bars, for sheds, markets and stations."""
    card = [("trim", -1.4, 1.4, -.1, 3.6), ("plain", -1.1, 1.1, .05, 3.2)]

    def high(p):
        w, h, r = 2.3, 3.3, 1.15
        voussoirs(p, r, h - r, .1, .26, 15, "white", -.05)
        for s in (-1, 1):
            for k in range(6):
                z = .03 + k * (h - r) / 6
                p.box(s * r, s * (r + (.26 if k % 2 else .18)), -.05, .1, z, z + (h - r) / 6 - .03, "white")
        p.box(-r - .3, r + .3, -.14, .1, -.14, 0, "white")
        p.prism(arch(w, h, 36), .09, .1, "glass", back=False, sides=False)
        p.ring([(0, .1), (0, .03), (-.05, .03), (-.05, .09)], "white", w, h, "round", 36, foot=False)
        for k in range(-3, 4):
            x = k * w / 7.4
            top = h - r + math.sqrt(max(0, r * r - x * x))
            p.box(x - .014, x + .014, .05, .09, 0, top, "white")
        for k in range(1, 9):
            z = k * h / 9
            half = r if z < h - r else math.sqrt(max(0, r * r - (z - h + r) ** 2))
            p.box(-half, half, .05, .09, z - (.03 if k == 5 else .014), z + (.03 if k == 5 else .014), "white")

    def low(p):
        w, h = 2.3, 3.3
        p.ring([(0, .05), (0, -.05), (.25, -.05), (.25, 0)], "trim", w, h, "round", 8, foot=False)
        p.prism(arch(w, h, 8), .05, .1, "plain", back=False, sides=False)
        p.box(-1.45, 1.45, -.14, 0, -.14, 0, "trim", skip="k")


@part("door-goods", kind="door", style="any", opening=[3.0, 3.6, "flat"], width=3.5, sill=0, top=.55, **SHEET)
class Goods:
    """Wide boarded double door of a goods shed, braced, under a flat arch of stone."""
    card = [("trim", -1.75, 1.75, 0, 4.0), ("joinery", -1.5, 1.5, 0, 3.6)]

    def high(p):
        w, h = 3.0, 3.6
        for s in (-1, 1):
            for k in range(7):
                z = k * h / 7
                p.box(s * w / 2, s * (w / 2 + (.25 if k % 2 else .17)), -.05, .1, z, z + h / 7 - .025, "white")
            for k in range(9):
                x0 = s * (.02 + k * .163)
                p.box(x0, x0 + s * .152, .06, .1, .04, h, "paint")
            for z in (.35, 1.75, 3.2):
                p.box(s * .03, s * 1.48, .02, .06, z - .09, z + .09, "paint")
            for a, b in ((.44, 1.66), (1.84, 3.11)):
                p.prism([(s * .05, a), (s * .25, a), (s * 1.46, b), (s * 1.26, b)], .025, .06, "paint")
            for z in (.35, 3.2):
                p.box(s * .7, s * 1.5, .0, .02, z - .035, z + .035, "iron")
            p.tube([(s * .14, -.01, 1.35), (s * .14, -.05, 1.4), (s * .14, -.05, 1.62), (s * .14, -.01, 1.67)], .016, "iron", 8)
        p.box(-w / 2, w / 2, .1, .12, 0, h, "dark", skip="klrtb")
        for k in range(13):
            x0, x1 = -1.5 + k * 3 / 13 + .012, -1.5 + (k + 1) * 3 / 13 - .012
            lean = lambda x: x * 1.16
            p.prism([(x0, h), (x1, h), (lean(x1), h + .42), (lean(x0), h + .42)], -.085 if k == 6 else -.05, .1, "white")
        p.box(-1.85, 1.85, -.12, 0, h + .44, h + .54, "white")

    def low(p):
        w, h = 3.0, 3.6
        p.ring([(0, .05), (0, -.05), (.22, -.05), (.22, 0)], "trim", w, h)
        p.box(-1.74, 1.74, -.06, 0, h + .2, h + .5, "trim", skip="kb")
        p.box(-w / 2, w / 2, .04, .1, 0, h, "joinery", skip="klrtb")


@part("column-iron", kind="column", style="british", height=4.2, radius=.13, stretch=[1.0, 2.9], round=True, **SHEET)
class IronColumn:
    """Slender cast-iron column with a leafy capital and open scrolled brackets, for platforms and arcades."""
    card = [("joinery", -.11, .11, 0, 4.2), ("joinery", -.36, .36, 3.86, 4.2)]

    def high(p):
        h = 4.2
        p.box(-.22, .22, -.22, .22, 0, .1, "paint")
        p.turned([(.2, .1), (.2, .3), (.17, .36), (.14, .42), (.14, .8), (.17, .84), (.17, .9), (.115, .95), (.1, 2.9), (.13, 2.93), (.13, 3.0), (.09, 3.03), (.09, 3.1), (.17, 3.4), (.19, 3.42)], "paint", 32)
        for k in range(8):
            a = TAU * k / 8
            p.tube([(.1 * math.cos(a), .1 * math.sin(a), 3.06), (.15 * math.cos(a), .15 * math.sin(a), 3.24), (.22 * math.cos(a), .22 * math.sin(a), 3.36), (.2 * math.cos(a), .2 * math.sin(a), 3.3)], [.035, .045, .03, .01], "paint", 8)
        p.box(-.2, .2, -.2, .2, 3.42, 3.5, "paint")
        p.box(-.08, .08, -.08, .08, 3.5, h, "paint")
        for s in (-1, 1):
            curve = lambda r0, off: [(s * (.08 + r0 * (1 - math.cos(math.pi / 2 * i / 14))), .0, 3.5 + off + (.66 - off) * math.sin(math.pi / 2 * i / 14)) for i in range(15)]
            p.tube(curve(.85, 0), .03, "paint", 10)
            p.tube([(s * .08, 0, 4.17), (s * .95, 0, 4.17)], .03, "paint", 8)
            for cx, cz, r in ((.26, 3.98, .14), (.5, 4.06, .085), (.66, 4.1, .05)):
                p.tube([(s * cx + r * math.cos(TAU * i / 20), 0, cz + r * math.sin(TAU * i / 20)) for i in range(20)], .018, "paint", 6, closed=True)

    def low(p):
        h = 4.2
        p.box(-.21, .21, -.21, .21, 0, .32, "joinery", skip="b")
        p.turned([(.155, .32), (.15, .85), (.115, .95), (.1, 2.95), (.1, 3.1), (.19, 3.42)], "joinery", 8, start=TAU / 16)
        p.box(-.2, .2, -.2, .2, 3.4, 3.5, "joinery")
        p.box(-.08, .08, -.08, .08, 3.5, h, "joinery", skip="tb")
        for s in (-1, 1):
            p.prism([(s * .08, 3.52), (s * .22, 3.82), (s * .5, 4.05), (s * .95, 4.14), (s * .95, h), (s * .08, h)], -.03, .03, "joinery")


@part("fan", kind="ornament", height=3.5, opening=[6.0, 3.0, "round"], detail=.62, free=True, **SHEET)
class Fan:
    """Great half-round window of iron and glass, six metres across, for the end of a hall."""
    card = [("trim", -3.4, 3.4, 0, 3.45)]

    def high(p):
        r = 3.0
        half = lambda q, n=48: [(q * math.cos(math.pi * i / n), q * math.sin(math.pi * i / n)) for i in range(n + 1)]
        voussoirs(p, r, 0, .1, .42, 21, "white", -.08)
        p.prism(half(r), .09, .1, "glass", back=False, sides=False)
        for q, t in ((r - .05, .05), (2.15, .045), (1.2, .045), (.45, .04)):
            p.tube([(x, .05, z) for x, z in half(q)], t, "white", 8)
        for k in range(1, 12):
            a = math.pi * k / 12
            p.tube([((.45 if k % 2 == 0 else 1.2) * math.cos(a), .05, (.45 if k % 2 == 0 else 1.2) * math.sin(a)), (r * math.cos(a), .05, r * math.sin(a))], .035 if k % 2 == 0 else .024, "white", 6)
        for k in range(12):
            a = math.pi * (k + .5) / 12
            p.tube([(1.68 * math.cos(a) + .15 * math.cos(TAU * i / 14), .05, 1.68 * math.sin(a) + .15 * math.sin(TAU * i / 14)) for i in range(14)], .02, "white", 6, closed=True)
        p.box(-r - .45, r + .45, -.14, .1, -.16, .06, "white")

    def low(p):
        r = 3.0
        half = lambda q, n=12: [(q * math.cos(math.pi * i / n), q * math.sin(math.pi * i / n)) for i in range(n + 1)]
        p.prism(half(r), .03, .1, "plain", back=False, sides=False)
        for a, b, c, d in zip(half(r), half(r)[1:], half(r + .42)[1:], half(r + .42)):
            p.prism([a, d, c, b], -.08, .05, "trim", back=False)
        p.box(-r - .45, r + .45, -.14, 0, -.16, .03, "trim", skip="k")


@part("window-moorish", kind="window", style="any", opening=[1.3, 2.5, "round"], width=1.9, sill=.9, top=.5, **SHEET)
class Moorish:
    """Cusped arch with a pierced screen, as on the mosques of Pettah."""
    card = [("trim", -.9, .9, -.1, 2.95), ("plain", -.6, .6, .05, 2.45)]

    def high(p):
        w, h, r = 1.3, 2.5, .65
        c = h - r
        cusp = [(r, 0), (r, c)]
        for k in range(7):                                # seven little arcs around the head
            for i in range(1, 9):
                a = math.pi * (k + i / 8) / 7
                q = r + .085 * math.sin(math.pi * i / 8)
                cusp.append((q * math.cos(a), c + q * math.sin(a)))
        cusp += [(-r, 0)]
        p.prism([(-.9, -.0), (.9, -.0), (.9, h + .4), (-.9, h + .4)], -.05, .0, "white", [cusp], back=False)
        p.prism([(-.98, h + .4), (.98, h + .4), (.98, h + .5), (-.98, h + .5)], -.14, 0, "white")
        p.prism(cusp, .1, .11, "dark", back=False, sides=False)
        for k in range(-9, 10):                           # the screen: two sets of slanting laths
            for lean in (-1, 1):
                pts = []
                for i in range(41):
                    z = h * i / 40
                    x = k * .2 + lean * z * .55
                    inside = abs(x) < r - .01 and (z < c or math.hypot(x, z - c) < r - .01)
                    if inside:
                        pts.append((x, .06 + .012 * lean, z))
                if len(pts) > 1:
                    p.tube([pts[0], pts[-1]], .02, "paint", 6)
        p.box(-.66, .66, .03, .09, c - .05, c + .05, "paint")
        p.box(-.98, .98, -.13, .0, -.12, 0, "white")
        for s in (-1, 1):
            p.turned([(.07, 0), (.07, .1), (.045, .14), (.045, c - .15), (.07, c - .1), (.08, c)], "white", 20, s * .76, -.07)

    def low(p):
        w, h = 1.3, 2.5
        p.prism([(-.9, 0), (.9, 0), (.9, h + .48), (-.9, h + .48)], -.06, 0, "trim", [arch(1.4, h + .05, 8)], back=False)
        p.prism(arch(1.42, h + .06, 8), .02, .1, "plain", back=False, sides=False)
        p.box(-.98, .98, -.13, 0, -.12, 0, "trim", skip="k")


@part("finial", kind="ornament", height=2.6, radius=.05, free=True, **SHEET)
class Finial:
    """Gilded spike with a ball, for domes and turrets."""
    card = [("plain", -.03, .03, 0, 2.3), ("plain", -.15, .15, .6, 1.0)]

    def high(p):
        p.turned([(.22, 0), (.22, .08), (.1, .16), (.08, .4), (.16, .46), (.1, .54), (.2, .7), (.22, .82), (.2, .94), (.08, 1.08), (.05, 1.2), (.1, 1.28), (.1, 1.34), (.04, 1.42), (.03, 2.2), (.0, 2.6)], "gold", 32)

    def low(p):
        p.turned([(.2, 0), (.09, .2), (.09, .5), (.21, .82), (.06, 1.15), (.09, 1.3), (.035, 1.5), (.012, 2.6)], "plain", 6)

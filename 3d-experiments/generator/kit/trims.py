"""The trim sheet: mouldings, railings and edges that run along a building.

Each is baked on one strip four metres long that repeats without a seam, so any repeat in
`high` must divide 4. `profile` is the simple section that goes into the game, [(outward,
height)] from the bottom up; `far` picks the points of it that the far version keeps.
"see_through" strips are flat, and the gaps in them are cut out of the picture.
"""
import math

from shapes import TAU, circle

LONG = 4.0
TRIMS = {}


def trim(name, profile, slot="trim", far=None, see_through=False, wall=True):
    def keep(high):
        TRIMS[name] = {"profile": profile, "slot": slot, "far": far or list(range(len(profile))), "see_through": see_through, "wall": wall, "high": high}
        return high
    return keep


def every(step, x0, x1, start=0.0):
    x = math.ceil((x0 - start) / step) * step + start
    while x < x1:
        yield round(x, 4)
        x += step


@trim("cornice", [(.04, 0), (.06, .13), (.13, .3), (.33, .34), (.35, .46), (.44, .6), (.44, .64), (0, .67)], far=[0, 2, 5, 7])
def cornice(p, x0, x1):
    """Classical cornice with dentils."""
    ogee = [(.35 + .085 * t + .012 * math.sin(TAU * t), .47 + .13 * t) for t in [i / 8 for i in range(9)]]
    p.extrude([(0, 0), (.04, 0), (.04, .055), (.055, .055), (.055, .11), (.07, .12), (.085, .14), (.085, .29), (.13, .3), (.15, .325), (.155, .34), (.33, .34), (.33, .345), (.345, .345), (.345, .455), (.355, .47), *ogee, (.44, .605), (.44, .64), (0, .67)], x0, x1, "white")
    for x in every(.2, x0, x1, .1):
        p.box(x - .058, x + .058, -.15, -.08, .165, .285, "white")


@trim("cornice-plain", [(.03, 0), (.06, .1), (.17, .2), (.24, .3), (.24, .35), (0, .37)], far=[0, 3, 5])
def cornice_plain(p, x0, x1):
    """Cornice without dentils, for lesser walls."""
    cove = [(.06 + .11 * (1 - math.cos(t)), .1 + .1 * math.sin(t)) for t in [math.pi / 2 * i / 8 for i in range(9)]]
    p.extrude([(0, 0), (.03, 0), (.03, .05), (.045, .055), (.05, .075), (.045, .095), *cove, (.18, .2), (.18, .235), (.2, .24), (.225, .265), (.235, .3), (.24, .3), (.24, .35), (0, .37)], x0, x1, "white")


@trim("string", [(.02, 0), (.09, .11), (.1, .2), (0, .23)], far=[0, 2, 3])
def string(p, x0, x1):
    """String course: marks a floor on British walls."""
    p.extrude([(0, 0), (.02, 0), (.02, .04), (.035, .045), (.045, .07), (.075, .1), (.09, .105), (.09, .12), (.1, .12), (.1, .2), (0, .23)], x0, x1, "white")


@trim("base", [(0, 0), (.07, .02), (.07, .1), (0, .17)], far=[0, 2, 3])
def base(p, x0, x1):
    """Foot of a wall, on top of the plinth."""
    p.extrude([(0, 0), (.055, .0), (.07, .015), (.075, .045), (.065, .075), (.045, .09), (.045, .1), (.02, .13), (.012, .165), (0, .17)], x0, x1, "white")


@trim("rail", [(-.14, 0), (.14, 0), (.19, .05), (.19, .13), (0, .17), (-.19, .13), (-.19, .05), (-.14, 0)], far=[2, 3, 5, 6], wall=False)
def rail(p, x0, x1):
    """Handrail on top of a balustrade."""
    p.extrude([(-.14, 0), (.14, 0), (.15, .02), (.17, .03), (.185, .05), (.185, .06), (.195, .06), (.195, .125), (.17, .14), (0, .17), (-.17, .14), (-.195, .125), (-.195, .06), (-.185, .06), (-.185, .05), (-.17, .03), (-.15, .02), (-.14, 0)], x0, x1, "white")


@trim("coping", [(0, 0), (.07, .02), (.1, .22), (.1, .28)], far=[1, 3])
def coping(p, x0, x1):
    """Moulded band along the edge of a gable. Height runs from the wall towards the edge."""
    p.extrude([(0, 0), (.05, .005), (.06, .03), (.045, .05), (.045, .12), (.06, .13), (.08, .17), (.085, .2), (.1, .2), (.1, .28)], x0, x1, "white")


@trim("archivolt", [(0, 0), (.05, 0), (.06, .14), (.09, .19), (.09, .23), (0, .25)], far=[1, 4])
def archivolt(p, x0, x1):
    """Moulding around an arch."""
    p.extrude([(0, 0), (.045, .0), (.045, .06), (.055, .06), (.055, .13), (.065, .14), (.08, .17), (.09, .175), (.09, .23), (0, .25)], x0, x1, "white")


@trim("band", [(.03, 0), (.03, .5)])
def band(p, x0, x1):
    """Plain plaster, for friezes, piers and caps."""
    p.box(x0, x1, -.03, 0, 0, .5, "white")


@trim("quoin", [(.045, 0), (.045, .5)])
def quoin(p, x0, x1):
    """Corner blocks, long and short. The strip runs up the corner; height is the distance from it."""
    for i, x in enumerate(every(.4, x0, x1)):
        p.box(x + .008, x + .392, -.045, 0, 0, .5 if i % 2 else .3, "white")


@trim("balustrade", [(0, 0), (0, .62)], see_through=True, wall=False)
def balustrade(p, x0, x1):
    """Turned balusters, for parapets and upper verandahs."""
    for x in every(.25, x0, x1, .125):
        p.box(x - .07, x + .07, -.07, .07, 0, .05, "white")
        p.turned([(.045, .05), (.055, .065), (.04, .085), (.045, .1), (.07, .16), (.078, .21), (.07, .27), (.045, .36), (.033, .44), (.035, .5), (.05, .52), (.05, .535), (.036, .55), (.055, .57)], "white", 28, x, 0)
        p.box(x - .07, x + .07, -.07, .07, .57, .62, "white")


@trim("railing-iron", [(0, 0), (0, .95)], slot="plain", see_through=True, wall=False)
def railing_iron(p, x0, x1):
    """Wrought iron with rings and scrolls."""
    for z, t in ((.06, .02), (.78, .015), (.92, .03)):
        p.box(x0, x1, -.02, .02, z, z + t, "iron")
    for x in every(.125, x0, x1):
        p.box(x - .009, x + .009, -.009, .009, 0, .92, "iron")
    for x in every(.25, x0, x1, .0625):
        p.tube([(x + .046 * math.cos(TAU * i / 20), 0, .855 + .046 * math.sin(TAU * i / 20)) for i in range(20)], .009, "iron", 6, closed=True)
    for x in every(.5, x0, x1, .0625):
        for s in (-1, 1):
            p.tube([(x + s * (.055 + .05 * (1 - k / 26) * math.cos(k * .42)), -.012, .42 + s * .1 + .05 * (1 - k / 26) * math.sin(k * .42)) for k in range(24)], .01, "iron", 6)
    for x in every(2.0, x0, x1):
        p.box(x - .022, x + .022, -.022, .022, 0, .95, "iron")


@trim("railing-timber", [(0, 0), (0, .95)], slot="joinery", see_through=True, wall=False)
def railing_timber(p, x0, x1):
    """Crossed bars, as on the upper verandah of the old hospital in Galle."""
    p.box(x0, x1, -.04, .04, .87, .95, "paint")
    p.box(x0, x1, -.025, .025, .1, .16, "paint")
    for x in every(1.0, x0, x1):
        p.box(x - .04, x + .04, -.035, .035, 0, .9, "paint")
        for s in (-1, 1):
            a, b = (x + .04, .16) if s > 0 else (x + .96, .16), (x + .96, .87) if s > 0 else (x + .04, .87)
            p.tube([(a[0], 0, a[1]), (b[0], 0, b[1])], .026, "paint", 6)
        p.box(x + .43, x + .57, -.03, .03, .455, .575, "paint")


@trim("valance", [(0, 0), (0, .42)], slot="trim", see_through=True, wall=False)
def valance(p, x0, x1):
    """Sawn boards hanging from the eaves."""
    p.box(x0, x1, -.02, .02, .34, .42, "paint")
    for x in every(.2, x0, x1, .1):
        half = .094
        tip = [(x - half, .34), (x - half, .14), (x - .06, .09), (x - .035, .1), (x, .0), (x + .035, .1), (x + .06, .09), (x + half, .14), (x + half, .34)]
        p.prism(tip[::-1], -.015, .005, "paint", [circle(.032, 20, x, .245), circle(.017, 14, x, .13)])


@trim("eaves", [(0, 0), (.6, 0)], slot="plain")
def eaves(p, x0, x1):
    """Underside of the eaves: rafters and whitewashed boards."""
    p.box(x0, x1, -.6, 0, .13, .15, "white")
    for x in every(.5, x0, x1, .25):
        p.box(x - .045, x + .045, -.6, 0, 0, .13, "teak")
    for y in (.16, .33, .5):
        p.box(x0, x1, -y - .025, -y + .025, .1, .13, "teak")


@trim("beam", [(-.13, 0), (.13, 0), (.13, .26), (-.13, .26), (-.13, 0)], slot="plain", far=[1, 2], wall=False)
def beam(p, x0, x1):
    """Teak beam on top of verandah columns."""
    p.box(x0, x1, -.13, .13, 0, .26, "teak", skip="lr")


@trim("fascia", [(.02, 0), (.02, .22)], slot="trim")
def fascia(p, x0, x1):
    """Painted board along the edge of the eaves."""
    p.box(x0, x1, -.02, 0, 0, .22, "paint", skip="lr")
    p.box(x0, x1, -.032, -.02, .16, .2, "paint", skip="lr")


@trim("ridge", [(.2, -.07), (.13, .07), (0, .13), (-.13, .07), (-.2, -.07)], slot="roof", far=[0, 2, 4], wall=False)
def ridge(p, x0, x1):
    """Clay ridge tiles, for ridges and hips."""
    half = lambda r, lift: [(r * math.cos(t), lift + r * math.sin(t)) for t in [math.pi * i / 14 for i in range(15)]]
    p.extrude([(.21, -.09), *[(a, b - .03) for a, b in half(.13, 0)], (-.21, -.09)], x0, x1, "white")
    for x in every(.4, x0, x1):
        p.extrude([(a, b * .85) for a, b in half(.15, 0)], x, x + .36, "clay", True)
        p.extrude([(a, b * .85) for a, b in half(.165, 0)], x + .34, x + .41, "clay", True)


@trim("sign", [(0, 0), (.06, 0), (.07, .6), (0, .62)], slot="joinery", far=[1, 2])
def sign(p, x0, x1):
    """Painted shop board."""
    p.box(x0, x1, -.045, 0, 0, .6, "paint", skip="lr")
    for z0, z1 in ((0, .06), (.54, .6)):
        p.extrude([(.045, z0), (.07, z0 + .01), (.075, (z0 + z1) / 2), (.07, z1 - .01), (.045, z1)], x0, x1, "paint")
    for z in (.1, .49):
        p.box(x0, x1, -.05, -.045, z, z + .012, "gold", skip="lr")

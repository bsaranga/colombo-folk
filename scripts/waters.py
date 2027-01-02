"""What the browser has to know about the water of the city, besides where it is. generate-city.py writes it to files.

Swell comes in from the south-west. It slows down where the sea gets shallow, so that its crests turn towards the beach, and it goes
round the ends of the breakwaters. Behind those the sea is calm. Lakes, canals and the river have no swell, but each has a colour of its own.

Two pictures of the whole city, north up:
  swell    red and green: an arrow that points to the moment in which a crest arrives, once round for every wave
           blue: how far the shore is; the square of it times SHORE_REACH is metres
  tones    the colour of deep water, and as its opacity how open the sea is: half is other water, then SHELTERED of the rest
           in the harbour, and all of it on the coast

On land both say what the nearest water says, so that a wave can run up the beach."""
import heapq
import math

import numpy as np
from PIL import Image
from scipy import ndimage

COARSE = 12                                # metres, of the map on which the swell travels
LONG, SHORT, SLOWS = 62, 34, (15, 420)     # metres from crest to crest out at sea and at the beach, and how far from the shore that changes
HEADING = 62                               # the compass direction that the swell goes in, in degrees
SPREAD = np.arange(38, 112, 9)             # and those that count for how open a place is
SHELTERED, SHORE_REACH = .3, 420

# Colours of deep water as they are on a screen: what grows in it, and what it carries.
OPEN, HARBOUR = (9, 58, 84), (14, 62, 66)
RIVER, CANAL = (53, 51, 25), (31, 31, 17)
LAKE, LAKE_GREEN = (4, 38, 40), (35, 54, 10)
PONDS = ((46, 28, 12), (10, 42, 26), (7, 33, 48), (42, 20, 34), (28, 44, 12))           # peat, bottle green, ink, plum, moss


def smooth(low, high, x):
    t = np.clip((x - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def nearest(values, known):
    """Each cell that is not known gets the value of the nearest one that is."""
    at = ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True)
    return values[tuple(at)]


def openness(sea):
    """How much of the swell reaches each cell of this map, from 0 to 1. Rows go north."""
    total, weights = np.zeros(sea.shape), 0
    rows = np.arange(len(sea), dtype=float)
    for heading in SPREAD:
        up = 1 / math.tan(math.radians(heading)) / 2                                     # cells to the north, for half a cell to the east
        much, left = math.cos(math.radians(heading - HEADING)) ** 4, np.ones(len(sea))
        for column in range(sea.shape[1]):
            for _ in range(2):
                left = np.interp(rows - up, rows, left, left=1) * sea[:, column]
                left[1:-1] += .03 * (left[:-2] + left[2:] - 2 * left[1:-1])              # a little of it turns into the shade
            total[:, column] += left * sea[:, column] * much
        weights += much
    return total / weights


def arrival(sea, from_shore, cell):
    """When a crest gets to each cell, counted in waves. It starts on the south and west of the map as a straight line, and takes the quickest way."""
    slow = cell / (SHORT + (LONG - SHORT) * smooth(*SLOWS, from_shore))                  # waves for each cell
    count, along, up = len(sea), math.sin(math.radians(HEADING)), math.cos(math.radians(HEADING))
    wide = sea.shape[1] + 2                                                              # with a rim of land, in one long list: plain Python is quick enough then
    edge = np.pad(sea, 1)
    free, cost = edge.ravel().tolist(), np.pad(slow, 1).ravel().tolist()
    when, done = [math.inf] * len(free), [not f for f in free]
    queue = []
    for row, column in [(r, 0) for r in range(count)] + [(0, c) for c in range(1, sea.shape[1])]:
        if sea[row, column]:
            k = (row + 1) * wide + column + 1
            when[k] = (column * along + row * up) * cell / LONG
            queue.append((when[k], k))
    heapq.heapify(queue)
    while queue:
        _, k = heapq.heappop(queue)
        if done[k]:
            continue
        done[k] = True
        for other in (k - 1, k + 1, k - wide, k + wide):
            if done[other]:
                continue
            a, b = min(when[other - 1], when[other + 1]), min(when[other - wide], when[other + wide])
            step = cost[other]
            new = min(a, b) + step if abs(a - b) >= step else (a + b + math.sqrt(2 * step * step - (a - b) ** 2)) / 2
            if new < when[other]:
                when[other] = new
                heapq.heappush(queue, (new, other))
    return np.array(when).reshape(edge.shape)[1:-1, 1:-1]


def soften(values, known, cells):
    """A blur that leaves out what is not known."""
    weight = ndimage.gaussian_filter(known.astype(float), cells)
    return ndimage.gaussian_filter(np.where(known, values, 0), cells) / np.maximum(weight, 1e-6)


def swell(terrain, cell):
    """On the map of the terrain: when a crest arrives, as an arrow (two maps), metres to the shore, and how much of the swell gets there."""
    sea, every = np.asarray(terrain.sea) > .5, COARSE // cell
    count = len(sea) // every
    water = sea.reshape(count, every, count, every).mean((1, 3)) > .99                   # a narrow breakwater holds the swell too
    far = np.maximum(-terrain.from_sea, 0)
    much = soften(openness(water), water, 1)
    when = arrival(water, far.reshape(count, every, count, every).mean((1, 3)), COARSE)
    known = water & np.isfinite(when)
    when = soften(np.where(known, when, 0), known, 1)
    when, much = (nearest(v, known) for v in (when, much))
    at = (np.arange(len(sea)) + .5) / every - .5
    at = np.meshgrid(at, at, indexing="ij")
    when, much = (ndimage.map_coordinates(v, at, order=1, mode="nearest") for v in (when, much))
    return np.cos(2 * np.pi * when), np.sin(2 * np.pi * when), ndimage.gaussian_filter(far, 1), np.clip(much, 0, 1)


def tones(terrain, much, cell):
    """Red, green and blue of deep water, on the map of the terrain."""
    wet, sea = np.asarray(terrain.water) > 0, np.asarray(terrain.sea) > .5
    dice = np.random.default_rng(11)
    cloud = lambda metres: ndimage.zoom(ndimage.gaussian_filter(dice.normal(size=(len(sea) // 5,) * 2), metres / cell / 5, mode="wrap"), 5, order=1)[:len(sea), :len(sea)]
    even = lambda c: smooth(-1.5, 1.5, c / c.std())[..., None]
    wide, patchy = even(cloud(260)), even(cloud(70))
    mix = lambda a, b, t: np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t
    out = mix(mix(HARBOUR, OPEN, smooth(.1, .6, much)[..., None]), (6, 76, 88), .35 * wide)

    names, count = ndimage.label(wet & ~sea, np.ones((3, 3)))
    size = np.bincount(names.ravel()) * cell ** 2
    half = ndimage.distance_transform_edt(wet & ~sea) * cell
    broad = ndimage.maximum_filter(half, int(120 / cell))                                # half the width of the water around here
    inner = wet & ~sea
    lake = mix(LAKE, LAKE_GREEN, patchy)
    thin = mix(CANAL, (22, 40, 30), wide)
    colour = mix(thin, lake, smooth(18, 42, broad)[..., None])
    river = np.asarray(terrain.river) > .5
    colour = np.where(river[..., None], mix(RIVER, (44, 52, 30), patchy), colour)
    small = size < 30000
    small[0] = False
    hues = np.array([PONDS[k % len(PONDS)] for k in range(count + 1)], float)
    colour = np.where(small[names][..., None], hues[names], colour)                      # a pond is all of one colour
    salty = np.exp(-ndimage.distance_transform_edt(~sea) * cell / 220)[..., None]        # docks, and canals where they open to the sea
    colour = np.where(river[..., None], colour, mix(colour, HARBOUR, salty))
    out[inner] = colour[inner]
    mouth = river & ndimage.binary_dilation(sea, iterations=3)
    if mouth.any():                                                                      # the river colours the sea where it comes out
        away = ndimage.distance_transform_edt(~mouth) * cell
        brown = (.85 * np.exp(-away / 420) * (.55 + .9 * patchy[..., 0]))[..., None] * sea[..., None]
        out = mix(out, (86, 82, 50), np.clip(brown, 0, .9))
    out = nearest(out, wet)
    return np.dstack([ndimage.gaussian_filter(out[..., i], 6 / cell) for i in range(3)])


def pictures(terrain, size, cell, own):
    """The two pictures, `size` pixels wide and `cell` metres to the pixel. own: metres to the cell of the maps of the terrain."""
    x, y, far, much = swell(terrain, own)
    line = (np.arange(size) + .5 - size / 2) * cell
    fine = np.meshgrid(line, line)
    wide = [v.reshape(size // 2, 2, size // 2, 2).mean((1, 3)) for v in fine]
    arrow = [terrain.sample(v, *fine) for v in (x, y)]
    long = np.maximum(np.hypot(*arrow), .2)
    shore = np.sqrt(np.clip(terrain.sample(far, *fine) / SHORE_REACH, 0, 1))
    swells = np.dstack([arrow[0] / long * .5 + .5, arrow[1] / long * .5 + .5, shore])
    belongs = ndimage.gaussian_filter(nearest((np.asarray(terrain.sea) > .5).astype(float), np.asarray(terrain.water) > 0), 10 / own)      # to the sea, or to other water
    opens = .5 + .5 * belongs * (SHELTERED + (1 - SHELTERED) * much)
    colour = tones(terrain, much, own)
    colours = np.dstack([*(terrain.sample(colour[..., i], *wide) / 255 for i in range(3)), terrain.sample(opens, *wide)])
    return [Image.fromarray((v.clip(0, 1) * 255).round().astype(np.uint8)[::-1]) for v in (swells, colours)]

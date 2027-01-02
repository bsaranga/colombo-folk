"""python3 scripts/test_terrain.py            (takes about half a minute)

Plans the city, makes its heights and a few squares of ground, and checks that they fit what stands there."""
import importlib
import json
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
import terrain  # noqa: E402
import waters  # noqa: E402
from terrain import FRAME, LOWEST, PLANTS, SQUARE, TREES, Grid  # noqa: E402

city = importlib.import_module("generate-city")
maps = importlib.import_module("generate-map")
SQUARES = {"fort": (-2000, 0), "bazaar": (0, 0), "foundry": (3000, 0), "country": (1000, -3000), "next to it": (2000, -3000)}


class Made(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ProcessPoolExecutor(6) as pool:
            cls.made = made = city.plan_city(maps, None, pool)
        _, region, _ = maps.survey()
        cls.pads = [m[4] for m in made.marks]
        cls.land = land = terrain.Terrain(made.surface, region, made.walls, cls.pads, [(Polygon(p["outline"][0], p["outline"][1:]), p["district"]) for p in city.read_land()])
        cls.painter = terrain.Painter(land)
        cls.squares = {name: cls.painter.square(*at) for name, at in SQUARES.items()}
        cls.rails = shapely.STRtree([line for lines in made.surface.rail.values() for line in lines])

    def plants(self, name):
        """The plants of a square, in metres of the map, and their kinds."""
        west, south = SQUARES[name]
        rows = np.concatenate(self.squares[name][3:])
        return np.column_stack([rows["x"] / 65535 * SQUARE + west, rows["y"] / 65535 * SQUARE + south]), np.array(PLANTS)[rows["kind"]]

    # --- heights ------------------------------------------------------------------------------
    def test_land_is_dry_and_water_is_level(self):
        land = self.land
        e, n = (v[::5, ::5].ravel() for v in land.middles)
        up, wet = land.height.at(np.column_stack([e, n])), land.water[::5, ::5].ravel()
        self.assertLess(up[wet > 40].max(), .01)
        self.assertGreater(np.percentile(up[wet < -40], 1), LOWEST * .9)

    def test_slopes_are_gentle(self):
        up = self.land.height.values
        slope = np.hypot(*np.gradient(up, terrain.STEP))[up > LOWEST]
        self.assertLess(np.percentile(slope, 99), .2)

    def test_railways_do_not_climb(self):
        climbs = []
        for line in self.rails.geometries:
            points = shapely.get_coordinates(line.segmentize(20))
            if line.length > 300:
                up = self.land.height.at(points)
                far = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(points, axis=0).T))])
                climbs.append(np.ptp(np.interp(np.arange(0, far[-1], 100), far, up)) / line.length)
        self.assertLess(np.percentile(climbs, 95), .05)

    def test_landmarks_stand_on_level_ground(self):
        """Or on a stone terrace, where they reach out over the water."""
        built = {id(pad): drop for pad, _, drop in self.land.terraces}
        for (slug, *_), pad, level in zip(self.made.marks, self.pads, self.land.levels):
            up = self.land.height.at(shapely.get_coordinates(shapely.segmentize(pad, 10)))
            self.assertLess(up.max() - level, .1, slug)
            self.assertLess(level - built.get(id(pad), .1) - up.min(), .01, slug)

    def test_no_building_floats_or_is_buried(self):
        lifted = []
        for (recipe, at), wall in zip(self.made.recipes, self.made.walls):
            outline, front = np.array(recipe["plan"]["outline"]) + at, recipe["plan"]["front"]
            fronts = [front] if isinstance(front, int) else front
            floor, deep = self.land.stand(outline, fronts)
            ground = self.land.height.at(shapely.get_coordinates(wall.exterior.segmentize(3)))
            self.assertLess(floor - deep, ground.min() + .05, recipe["name"])
            doors = [(outline[i] + outline[(i + 1) % len(outline)]) / 2 for i in fronts]
            step = floor - self.land.height.at(doors)
            self.assertGreater(step.min(), 0, recipe["name"])
            lifted.append(step.max())
        self.assertLess(np.percentile(lifted, 98), 1)
        self.assertLess(max(lifted), 3)

    # --- the edge of the region ---------------------------------------------------------------
    def test_the_land_ends_exactly_at_the_edge_of_the_region(self):
        region = self.land.region
        whole, rim = city.land_edge(self.land)
        flat = upright = 0
        for name, pieces in rim.pieces.items():
            middle = np.array([int(v) for v in name.split("-")]) * 1000 - terrain.HALF + 500
            for at, normal, _, _, index in pieces:
                a, b, c = at[index].transpose(1, 0, 2)
                size = np.linalg.norm(np.cross(b - a, c - a)[:, 2:], axis=1).sum() / 2
                flat, upright = flat + size, upright + (size < 1e-9)
                self.assertTrue(shapely.dwithin(region, shapely.points(at[:, :2] + middle), 1e-6).all(), name)
        self.assertAlmostEqual(whole.sum() * terrain.STEP ** 2 + flat, region.area, delta=1)
        self.assertGreater(upright, region.length / terrain.STEP)

    def test_nothing_grows_or_stands_outside_the_region(self):
        region = self.land.region
        for west, south in ((-4000, 4000), (3000, 2000), (4000, 0), (-3000, -6000)):            # squares on the edge
            _, _, _, trees, under = self.painter.square(west, south)
            rows = np.concatenate([trees, under])
            at = shapely.points(rows["x"] / 65535 * SQUARE + west, rows["y"] / 65535 * SQUARE + south)
            self.assertTrue(shapely.contains(region, at).all())
            for pieces in city.rails_and_bridges(self.painter, west, south).pieces.values():
                for at, *_ in pieces:
                    self.assertTrue(shapely.dwithin(region, shapely.points(at[:, :2] + (west + 500, south + 500)), 3).all())
        self.assertTrue(shapely.covers(region, self.made.walls + self.pads).all())

    # --- ground -------------------------------------------------------------------------------
    def test_crowded_places_are_paved_and_empty_ones_green(self):
        land, at = self.land, np.array([w.centroid.coords[0] for w in self.made.walls])
        near = shapely.STRtree([w.centroid for w in self.made.walls])
        count = np.bincount(near.query(shapely.points(at), "dwithin", 100)[0], minlength=len(at))
        paved, green = (land.sample(m, at[:, 0], at[:, 1]) for m in (land.paved, land.green))
        crowded, lonely = count > np.percentile(count, 90), count < np.percentile(count, 10)
        self.assertGreater(paved[crowded].mean(), .8)
        self.assertLess(paved[lonely].mean(), .05)
        grown = {name: len(self.squares[name][3]) for name in SQUARES}
        self.assertGreater(grown["country"], 4 * grown["fort"])

    def test_streets_lie_where_they_are_on_the_map_and_are_narrower_in_the_country(self):
        for name in ("bazaar", "country"):
            (west, south), picture = SQUARES[name], np.asarray(self.squares[name][0]).astype(float)[::-1]
            pieces = [p for p in self.painter.pieces if p[3] == "local"]
            at = np.array([(a + b) / 2 for a, b, *_ in pieces]) - (west, south)
            inside = (at > 20).all(1) & (at < SQUARE - 20).all(1)
            row, column = (at[inside, i].astype(int) + (FRAME - SQUARE) // 2 for i in (1, 0))
            self.assertGreater((picture[row, column] > 128).mean(), .99, name)
        wide = {name: np.median([p[2] for p in self.painter.pieces if p[3] == "local" and low <= p[4] <= high]) for name, low, high in (("town", .9, 1), ("country", 0, .1))}
        self.assertLess(wide["country"], wide["town"] * .8)

    def test_neighbouring_squares_match_at_their_border(self):
        a, b = (np.asarray(self.squares[name][0]).astype(int) for name in ("country", "next to it"))
        self.assertLess(np.abs(a[:, -24:] - b[:, :24])[30:-30].mean(), 1.5)

    # --- water --------------------------------------------------------------------------------
    def test_the_sea_is_told_from_other_water(self):
        _, tones = waters.pictures(self.land, 2048, 6, terrain.CELL)
        tones = np.asarray(tones)[::-1].astype(float)
        at = lambda east, north: tones[int((north + 6144) // 12), int((east + 6144) // 12)]
        opens = lambda *spot: at(*spot)[3] / 255 * 2 - 1
        self.assertGreater(opens(-2500, -2500), .95)                                                      # off the coast
        for harbour in ((-900, 3000), (-2900, 2800)):
            self.assertAlmostEqual(opens(*harbour), waters.SHELTERED, delta=.08)
        for inland in ((25, -192), (-491, -1244), (2695, 4220), (4577, -3884)):                           # Beira Lake, the river, a canal
            self.assertAlmostEqual(opens(*inland), 0, delta=.02)
        light = lambda *spot: at(*spot)[:3] @ (.21, .72, .07)
        for lake in ((25, -192), (-491, -1244)):
            self.assertLess(light(*lake), light(-2500, -2500))

    def test_waves_run_towards_the_beach(self):
        x, y, far, much = waters.swell(self.land, terrain.CELL)
        north, east = np.nonzero((far > 30) & (far < 60) & (much > .6) & self.land.inside)
        up, right = (v[north, east] for v in np.gradient(far))
        later = lambda i, j: np.arctan2(x[north, east] * y[i, j] - y[north, east] * x[i, j], x[north, east] * x[i, j] + y[north, east] * y[i, j])
        shoreward = -(later(north, east + 1) * right + later(north + 1, east) * up)
        self.assertGreater(len(north), 1000)
        self.assertGreater((shoreward > 0).mean(), .97)

    def test_bridges_cross_the_water_and_do_not_follow_it(self):
        wet = shapely.STRtree(self.land.wet)
        for west, south in SQUARES.values():
            for points, *_ in self.painter.crossings(west, south):
                line = LineString(points)
                over = shapely.union_all([self.land.wet[i] for i in wet.query(line, "intersects")]).intersection(line).length
                self.assertGreater(over, 1)
                self.assertLess(line.length - over, 45)

    # --- plants -------------------------------------------------------------------------------
    def test_nothing_grows_in_houses_streets_water_or_rails(self):
        walls = shapely.STRtree(self.made.walls)
        for name, (west, south) in SQUARES.items():
            at, kinds = self.plants(name)
            points = shapely.points(at)
            self.assertEqual(len(walls.query(points, "intersects")[0]), 0, name)
            self.assertEqual(len(self.rails.query(points, "dwithin", 2)[0]), 0, name)
            self.assertLess(self.land.sample(self.land.water, *at.T).max(), 4, name)          # the map's cells are 4 metres
            street = np.asarray(self.squares[name][0])[::-1][tuple(((at - (west, south)).astype(int) + (FRAME - SQUARE) // 2).T[::-1])]
            self.assertLess((street > 133).mean(), .003, name)
            trees = np.isin(kinds, TREES)
            self.assertTrue(trees.any() and (~trees).any(), name)

    def test_a_square_comes_out_the_same_each_time(self):
        again = self.painter.square(*SQUARES["bazaar"])
        self.assertEqual(again[3].tobytes(), self.squares["bazaar"][3].tobytes())


class Plants(unittest.TestCase):
    def test_the_browser_numbers_them_the_same_way(self):
        known = json.loads((city.LIBRARY / "plants.json").read_text())["plants"]
        self.assertEqual(tuple(known), PLANTS)
        for name in TREES:
            self.assertIn("far", known[name])


class Heights(unittest.TestCase):
    def test_between_the_points_lie_triangles(self):
        grid = Grid(0, 0, 10, np.array([[0., 1, 0], [2, 7, 0], [0, 0, 0]]))
        up = grid.at([(0, 0), (10, 0), (10, 10), (5, 0), (5, 5), (7.5, 2.5), (2.5, 7.5)])
        np.testing.assert_allclose(up, [0, 1, 7, .5, 3.5, 2.25, 2.75], atol=.01)


if __name__ == "__main__":
    unittest.main(verbosity=2)

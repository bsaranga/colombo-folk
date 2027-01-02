"""python3 scripts/test_city.py            (takes about half a minute)

Plans the city without making it, and checks that nothing stands where it should not."""
import importlib
import json
import math
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box

sys.path.insert(0, str(Path(__file__).resolve().parent))
city = importlib.import_module("generate-city")
maps = importlib.import_module("generate-map")
import seeds  # noqa: E402
from recipe import check, choose, fill, merge  # noqa: E402


class City(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ProcessPoolExecutor(6) as pool:
            made = city.plan_city(maps, None, pool)
        cls.marks = made.marks
        cls.roads = shapely.STRtree([band for groups in made.drawing.roads.values() for (_, group, width, _), lines in groups
                                     if group not in ("foot", "construction") for band in shapely.buffer(lines.tree.geometries, width / 2, cap_style="flat")])
        cls.rails = shapely.STRtree([line.buffer(1.3) for lines in made.surface.rail.values() for line in lines])
        cls.stands = [(r["name"], r["type"], shape) for (r, _), shape in zip(made.recipes, made.walls)]
        cls.stands += [(slug, "landmark", area) for slug, _, _, _, area in cls.marks]
        cls.models = made.models
        cls.stands += [(model, "model", area) for model, _, _, area in cls.models]
        cls.grown = [(r, shape) for (r, _), shape in zip(made.recipes, made.walls) if r["plan"]["source"].startswith("parcel:") and "-" in r["name"] and r["type"] != "canopy" and r["name"][0].isdigit()]
        cls.plots = {p["id"]: p for p in json.loads(city.LAND.read_text())["plots"]}
        cls.plot_of = lambda self, recipe: self.plots[recipe["name"].rsplit("-", 1)[0]]

    def taken(self, tree, shape):
        return shapely.union_all([tree.geometries[i] for i in tree.query(shape, "intersects")]).intersection(shape).area

    def test_nothing_blocks_a_street(self):
        bad = [(name, round(on)) for name, kind, shape in self.stands if (on := self.taken(self.roads, shape)) > max(6, (.1 if kind == "canopy" else .03) * shape.area)]
        self.assertEqual(bad, [])

    def test_only_platform_roofs_stand_over_rails(self):
        bad = [(name, round(on)) for name, kind, shape in self.stands if kind != "canopy" and (on := self.taken(self.rails, shape)) > 2]
        self.assertEqual(bad, [])

    def test_buildings_do_not_overlap(self):
        tree, bad = shapely.STRtree([shape for *_, shape in self.stands]), []
        for i, (name, _, shape) in enumerate(self.stands):
            bad += [(name, self.stands[k][0]) for k in tree.query(shape) if k != i and shape.intersection(self.stands[k][2]).area > .04 * shape.area]
        self.assertEqual(bad, [])

    def test_every_building_stands_on_its_plot_and_faces_a_street(self):
        off, astray = [], []
        for recipe, shape in self.grown:
            plot = self.plot_of(recipe)
            if shape.difference(Polygon(plot["outline"][0]).buffer(.8)).area > .02 * shape.area:
                off.append(recipe["name"])
            front = recipe["plan"]["front"]
            corners, i = list(shape.exterior.coords)[:-1], front if isinstance(front, int) else front[0]
            middle = np.add(corners[i], corners[(i + 1) % len(corners)]) / 2
            bearing = math.radians(recipe["place"]["bearing"])
            ahead = LineString([middle, middle + np.array([math.sin(bearing), math.cos(bearing)]) * 24])
            if ahead.distance(shapely.MultiLineString([LineString(f) for f in plot["fronts"]])) > 1:
                astray.append(recipe["name"])
        self.assertEqual(off, [])
        self.assertLess(len(astray), .005 * len(self.grown), astray)            # at the tip of a wedge, the street may be just beside it

    def test_every_model_stands_on_its_plot_and_looks_at_a_street(self):
        names = [(model, name) for model, plots in json.loads(city.PLACED.read_text()).items() for name in plots]
        self.assertEqual([m[0] for m in self.models], [model for model, _ in names])
        for (model, name), (_, middle, faces, ground) in zip(names, self.models):
            plot, turn = self.plots[name], math.radians(faces)
            with self.subTest(model, plot=name):
                self.assertLess(ground.difference(Polygon(plot["outline"][0], plot["outline"][1:])).area, 1)
                self.assertTrue(ground.centroid.distance(Point(middle)) < .1)
                ahead = LineString([middle, np.add(middle, [math.sin(turn) * 14, math.cos(turn) * 14])])
                self.assertLess(ahead.distance(shapely.MultiLineString([LineString(f) for f in plot["fronts"]])), .1)

    def test_land_that_is_kept_open_stays_open(self):
        open_plots = [name for name, size in json.loads(city.DISTRICTS.read_text())["plots"].items() if size is None]
        self.assertEqual([r["name"] for r, _ in self.grown if self.plot_of(r)["id"] in open_plots], [])

    def test_as_many_are_built_as_the_chances_say(self):
        """On every twelfth plot, from the edge of a hotspot to its middle."""
        frame, _, _ = maps.survey()
        town = seeds.Town(seeds.read_hotspots(lambda lat, lon: frame.ground(lon, lat)))
        expected, built = {}, {}
        for plot in list(self.plots.values())[::12]:
            shape = Polygon(plot["outline"][0], plot["outline"][1:])
            kind = seeds.kind_of(plot, shape, town) if plot["fronts"] else None
            if kind is None:
                continue
            here = {s.name for s in seeds.seed_plot(plot, town)}
            for i, parcel in enumerate(seeds.parcels_of(plot, shape, town.blocks["kinds"][kind])):
                chance = seeds.chance(town.hotspots, *np.mean(list(parcel.exterior.coords)[:-1], axis=0))
                level = int(chance * 5)
                expected[level] = expected.get(level, 0) + chance
                built[level] = built.get(level, 0) + (f"{plot['id']}-{i}" in here)
        many = {level: built[level] / n for level, n in expected.items() if n > 60}
        self.assertGreater(len(many), 2, expected)
        for level, share in many.items():                                      # some parcels are too small or too odd for any building
            self.assertTrue(.65 < share < 1.15, many)

    def test_every_landmark_has_a_place_in_the_game(self):
        world = {"/places/" + p["slug"] for p in json.loads((city.ROOT / "web/Data/world.json").read_text())["places"]}
        world |= {"/buildings/" + b["slug"] for b in json.loads((city.ROOT / "web/Data/buildings.json").read_text())}
        self.assertEqual([m[0] for m in self.marks if m[3] not in world], [])


class Blocks(unittest.TestCase):
    """data/blocks.json"""
    blocks = json.loads(seeds.BLOCKS.read_text())

    def test_every_district_has_its_blocks(self):
        self.assertEqual(set(self.blocks["districts"]), {d["slug"] for d in json.loads(city.DISTRICTS.read_text())["districts"]})
        self.assertEqual({kind for weights in self.blocks["districts"].values() for kind in weights}, set(self.blocks["kinds"]))

    def test_the_generator_understands_every_building(self):
        for name, kind in self.blocks["kinds"].items():
            for thing in (kind, *kind["buildings"]):
                self.assertLessEqual(set(thing.get("likes", {})), {"centre", *seeds.NEAR}, name)
            for building in kind["buildings"]:
                self.assertIn(building["stands"], ("street", "yard", "garden"))
                (_, wide), (_, deep) = building["wide"], building["deep"]
                for seed in range(12):
                    recipe = merge({"schemaVersion": 1, "seed": seed, "plan": {"outline": [[0, 0], [wide, 0], [wide, deep], [0, deep]]}}, choose(building["recipe"], seed))
                    check(recipe)
                    fill(recipe)


class Rules(unittest.TestCase):
    """seeds.py, on a made-up plot of 120 x 60 m with a street on its south and west sides."""
    KIND = {"parcel": {"front": 10, "depth": 24}, "likes": {}, "buildings": [{"weight": 1, "stands": "street", "wide": [5, 16], "deep": [10, 16], "recipe": {"type": "shophouse"}}]}

    def plot(self, **more):
        return {"id": "1e-1n", "at": [60, 30], "district": "d", "outline": [[[0, 0], [120, 0], [120, 60], [0, 60]]], "fronts": [[[0, 0], [120, 0]], [[0, 60], [0, 0]]], "kept": [], "cut": None, "parcels": [], **more}

    def town(self, peak=1., spread=1e6, kind=None, **near):
        return seeds.Town([seeds.Hotspot((0, 0), spread, peak)], blocks={"districts": {"d": {"k": 1}}, "kinds": {"k": kind or self.KIND}}, **near)

    def test_the_chance_is_that_of_the_studio(self):
        """The same numbers as in tests/DensityTests.cs."""
        one, other = seeds.Hotspot((0, 0), 200, .8), seeds.Hotspot((200, 0), 200, .8)
        self.assertEqual(seeds.chance([], 0, 0), 0)
        self.assertAlmostEqual(seeds.chance([one], 0, -200), .8 * .606531, 6)
        self.assertAlmostEqual(seeds.chance([one, other], 0, 0), 1 - .2 * (1 - .8 * .606531), 6)

    def test_a_growing_hotspot_adds_buildings_and_changes_none(self):
        few, many, all_of_them = ({s.name: s.shape for s in seeds.seed_plot(self.plot(), self.town(peak))} for peak in (.3, .7, 1))
        self.assertTrue(0 < len(few) < len(many) < len(all_of_them))
        for name, shape in few.items():
            self.assertTrue(shape.equals(many[name]))
        self.assertEqual(seeds.seed_plot(self.plot(), self.town(0)), [])

    def test_a_row_is_straight_and_fronts_on_the_street(self):
        row = [s for s in seeds.seed_plot(self.plot(), self.town()) if s.facing[1] < -.9]
        self.assertGreater(len(row), 9)
        for s in row:
            self.assertAlmostEqual(s.shape.bounds[1], 0, delta=.3)
            self.assertLess(s.shape.bounds[3], 17)

    def test_a_corner_has_two_fronts(self):
        (corner,) = [s for s in seeds.seed_plot(self.plot(), self.town()) if s.shape.distance(Point(0, 0)) < 1]
        plan = seeds.recipe_of(corner, [], lambda s: shapely.affinity.translate(s, 373623, 766037))["plan"]
        self.assertEqual(len(plan["front"]), 2)

    def test_a_model_looks_at_the_water_and_keeps_off_taken_ground(self):
        """Streets to the south and west; the water is in the west, and then across the southern street."""
        for water, faces in ((box(-60, -500, -20, 500), 270), (box(-500, -60, 500, -20), 180)):
            ground, middle, looks = seeds.site(self.plot(), (30, 20), water, shapely.STRtree([]))
            self.assertAlmostEqual(looks, faces, 3)
            self.assertAlmostEqual(ground.area, 600, 3)
            self.assertLess(ground.difference(box(0, 0, 120, 60)).area, .5)
            other, *_ = seeds.site(self.plot(), (30, 20), water, shapely.STRtree([ground]))
            self.assertTrue(other.disjoint(ground))
        self.assertIsNone(seeds.site(self.plot(), (70, 70), water, shapely.STRtree([])))

    def test_a_villa_stands_in_its_garden(self):
        kind = {"parcel": {"front": 40, "depth": 50}, "likes": {}, "buildings": [{"weight": 1, "stands": "garden", "wide": [14, 20], "deep": [11, 15], "recipe": {"type": "bungalow"}}]}
        villas = seeds.seed_plot(self.plot(), self.town(kind=kind))
        self.assertGreater(len(villas), 1)
        for s in villas:
            self.assertGreater(s.shape.distance(LineString([(0, 60), (0, 0), (120, 0)])), 3)

    def test_what_does_not_fit_is_passed_over(self):
        big = {"weight": 1000, "stands": "street", "wide": [50, 60], "deep": [20, 30], "recipe": {"type": "grand"}}
        found = seeds.seed_plot(self.plot(), self.town(kind={**self.KIND, "buildings": [big, *self.KIND["buildings"]]}))
        self.assertEqual({s.recipe["type"] for s in found}, {"shophouse"})

    def test_parcels_of_the_studio_come_first(self):
        found = seeds.seed_plot(self.plot(cut=[12, 30, 1], parcels=[[[20, 0], [32, 0], [32, 30], [20, 30]]]), self.town())
        self.assertEqual([s.name for s in found], ["1e-1n-0"])
        self.assertTrue(box(19.9, -.1, 32.1, 30).contains(found[0].shape))

    def test_sheds_gather_at_the_water(self):
        kinds = {"k": self.KIND, "wet": {**self.KIND, "likes": {"water": 1000}}}
        for sea, expected in (([box(0, -50, 120, -40)], "wet"), ([box(0, -5000, 120, -4000)], None)):
            town = seeds.Town([seeds.Hotspot((0, 0), 1e6, 1)], sea, blocks={"districts": {"d": {"k": 1, "wet": .1}}, "kinds": kinds})
            found = {seeds.kind_of(self.plot(id=f"{i}e-1n"), Polygon(self.plot()["outline"][0]), town) for i in range(12)}
            self.assertTrue(found == {"wet"} if expected else "k" in found)

    def test_a_roof_at_a_station_covers_its_platform_but_no_street(self):
        rails, roads = shapely.STRtree([box(0, 99, 400, 101)]), shapely.STRtree([box(300, 0, 310, 400)])
        found = {"platform": (box(100, 95, 250, 105), {"railway": "platform"}), "over a road": (box(280, 95, 330, 105), {"building": "roof"}),
                 "bus stop": (box(100, 200, 150, 210), {"public_transport": "station"}), "shop": (box(100, 102, 120, 110), {"building": "yes"})}
        self.assertEqual([s.name for s in seeds.platform_roofs(found, rails, roads)], ["platform"])

    def test_of_two_on_the_same_ground_the_larger_stays(self):
        seed = lambda name, shape: seeds.Seed(name, shape, (0, -1), {"type": "shophouse"})
        kept = seeds.apart([seed("small", box(0, 0, 10, 10)), seed("large", box(5, 0, 40, 10)), seed("beside", box(40, 0, 50, 10))])
        self.assertEqual([s.name for s in kept], ["large", "beside"])


if __name__ == "__main__":
    unittest.main()

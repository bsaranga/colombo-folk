"""python3 scripts/test_land.py            (takes about fifteen seconds)

Divides land of several kinds, and checks that the plots and parcels make sense."""
import importlib
import json
import sys
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import shapely
from shapely.geometry import LineString, Polygon, box

sys.path.insert(0, str(Path(__file__).resolve().parent))
import land  # noqa: E402

make = importlib.import_module("generate-land")
maps = importlib.import_module("generate-map")
SIZES = [(7, 25), (20, 32), (32, 45)]


def shape(rings):
    return Polygon(rings[0], rings[1:])


def check(job):
    """What is wrong with the parcels of one plot: (plot, problem). Runs in its own process."""
    plot, size = job
    ground, streets = shape(plot["outline"]), shapely.union_all([LineString(f) for f in plot["fronts"]]).buffer(1.3)
    shapely.prepare(streets)
    parcels = [Polygon(p) for p in make.divide((plot, (*size, 1)))]
    bad = [f"{i} is broken" for i, p in enumerate(parcels) if not p.is_valid]
    if not bad and parcels:
        together = shapely.union_all(parcels)
        overlap = sum(p.area for p in parcels) - together.area
        bad += [f"{overlap:.0f} m² overlap"] if overlap > .004 * together.area + 1 else []
        bad += [f"{out:.0f} m² outside"] if (out := together.difference(ground).area) > .002 * together.area + 1 else []
        bad += [f"{on:.0f} m² on {k['name']}" for k in plot["kept"] if (on := together.intersection(Polygon(k["outline"])).area) > 2]
        bad += [f"{i} has no street" for i, p in enumerate(parcels) if p.exterior.intersection(streets).length < .3 * size[0]]
        bad += [f"{i} is {p.area:.0f} m²" for i, p in enumerate(parcels) if p.area < .3 * size[0] * min(size[1], 1.5 * size[0])]
    return [(plot["id"], size, b) for b in bad], len(parcels), sum(streets.contains(LineString(p.exterior.coords[:2])) for p in parcels)


class Region(unittest.TestCase):
    """The real map."""
    @classmethod
    def setUpClass(cls):
        cls.world = make.measure()
        cls.plots = cls.world["plots"]
        cls.shapes = [shape(p["outline"]) for p in cls.plots]

    def test_every_plot_has_its_own_id_and_a_proper_shape(self):
        self.assertGreater(len(self.plots), 1000)
        self.assertEqual(len({p["id"] for p in self.plots}), len(self.plots))
        self.assertTrue(all(s.is_valid and s.area > .9 * land.SMALLEST for s in self.shapes))

    def test_plots_leave_streets_rails_and_water_free(self):
        frame, region, project = maps.survey()
        ground, streets = maps.Ground(project, region), land.Streets(maps, project)
        everything = shapely.union_all(self.shapes)
        self.assertLess(sum(s.area for s in self.shapes) - everything.area, 5)
        # Straightening its sides lets a plot take up to 0.8 m of the pavement.
        for name, taken in {"streets": streets.area.buffer(-.85), "water": ground.inland, "sea": ground.sea,
                            "rails": shapely.union_all([line.buffer(2) for lines in ground.rail.values() for line in lines])}.items():
            self.assertLess(everything.intersection(taken).area, .0005 * everything.area, name)

    def test_landmarks_have_a_parcel_of_their_own(self):
        kept = {k["name"] for p in self.plots for k in p["kept"]}
        for name in ("Town Hall", "National Museum", "Old Parliament", "Old Dutch Hospital", "Galle Face Hotel"):
            self.assertIn(name, kept)

    def test_parcels_are_sound(self):
        jobs = [(p, SIZES[i % 3]) for i, p in enumerate(self.plots)]
        with ProcessPoolExecutor() as pool:
            results = list(pool.map(check, jobs, chunksize=8))
        parcels = sum(r[1] for r in results)
        problems = [b for r in results for b in r[0]]
        self.assertGreater(parcels, 20000)
        self.assertLess(len(problems), .002 * parcels, problems[:20])
        self.assertGreater(sum(r[2] for r in results), .93 * parcels, "parcels that start with their front")


class Rules(unittest.TestCase):
    """Made-up land, where the answer is known."""
    def plot(self, width, depth, streets):
        b = land.Plot(box(0, 0, width, depth))
        sides = {"south": [(0, 0), (width, 0)], "east": [(width, 0), (width, depth)], "north": [(width, depth), (0, depth)], "west": [(0, depth), (0, 0)]}
        b.fronts = sorted((LineString(sides[s]) for s in streets), key=lambda line: -line.length)
        return b

    def test_two_streets_give_two_rows_back_to_back(self):
        parcels = land.cut(self.plot(100, 50, ["south", "north"]), 10, 25, 1)
        self.assertEqual(len(parcels), 20)
        self.assertAlmostEqual(sum(p.area for p in parcels), 5000, delta=10)

    def test_a_shallow_plot_has_one_row_right_through(self):
        parcels = land.cut(self.plot(100, 30, ["south", "north"]), 10, 25, 1)
        self.assertEqual(len(parcels), 10)
        self.assertAlmostEqual(sum(p.area for p in parcels), 3000, delta=10)

    def test_the_middle_of_a_large_plot_stays_undivided(self):
        parcels = land.cut(self.plot(200, 200, ["south", "north", "east", "west"]), 10, 25, 1)
        self.assertTrue(all(not p.buffer(-.5).intersects(box(30, 30, 170, 170)) for p in parcels))

    def test_land_without_a_street_has_no_parcels(self):
        self.assertEqual(land.cut(self.plot(100, 50, []), 10, 25, 1), [])

    def test_the_same_settings_give_the_same_parcels(self):
        p = self.plot(100, 50, ["south"])
        self.assertEqual(land.cut(p, 10, 25, 1), land.cut(p, 10, 25, 1))
        self.assertNotEqual(land.cut(p, 10, 25, 1), land.cut(p, 10, 25, 2))


class Plan(unittest.TestCase):
    """districts.json to land.json, on a small piece of land."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.plan, self.land = Path(folder.name) / "districts.json", Path(folder.name) / "land.json"
        plot = lambda e: {"id": land.id_of(e, 25), "at": [e, 25], "area": 5000, "outline": [[[e - 50, 0], [e + 50, 0], [e + 50, 50], [e - 50, 50]]],
                            "fronts": [[[e - 50, 0], [e + 50, 0]]], "kept": [], "district": None, "cut": None, "parcels": []}
        self.land.write_text(json.dumps({"originE": 373623, "originN": 766037, "plots": [plot(0), plot(200), plot(400)], "suggested": []}))

    def district(self, slug, west, east, parcels=None):
        frame = maps.Frame(373623, 766037)
        return {"slug": slug, "outline": [list(frame.wgs84(*c)) for c in ((west, -20), (east, -20), (east, 80), (west, 80))], "parcels": parcels}

    def run_with(self, districts, plots=None):
        self.plan.write_text(json.dumps({"districts": districts, "plots": plots or {}}))
        sys.argv = ["generate-land.py", "--parcels", "--districts", str(self.plan), "--land", str(self.land)]
        make.main()
        return json.loads(self.land.read_text())["plots"]

    def test_the_smallest_district_around_a_plot_has_it(self):
        found = self.run_with([self.district("town", -100, 300), self.district("market", -60, 60)])
        self.assertEqual([p["district"] for p in found], ["market", "town", None])

    def test_a_plot_can_differ_from_its_district(self):
        size = lambda front: {"front": front, "depth": 25, "seed": 1}
        found = self.run_with([self.district("town", -100, 500, size(10))], {"200e-25n": size(20), "400e-25n": None})
        self.assertEqual([len(p["parcels"]) for p in found], [10, 5, 0])
        found = self.run_with([self.district("town", -100, 500)])
        self.assertEqual([len(p["parcels"]) for p in found], [0, 0, 0])


if __name__ == "__main__":
    unittest.main()

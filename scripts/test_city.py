"""python3 scripts/test_city.py            (takes about ten seconds)

Plans the city without making it, and checks that nothing stands where it should not."""
import importlib
import sys
import unittest
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon, box

sys.path.insert(0, str(Path(__file__).resolve().parent))
city = importlib.import_module("generate-city")
maps = importlib.import_module("generate-map")
from plots import Plot, Plots, rectangle  # noqa: E402


class City(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        frame, region, project = maps.survey()
        cls.recipes, cls.marks, walls = city.plan_buildings(city.FORT_AND_PETTAH, frame, region, maps, project)
        ground = city.stop_at(walls, maps.Ground(project, region, city.modern))
        cls.roads = shapely.STRtree([band for groups in ground.at(city.DETAIL).roads.values() for (_, group, width, _), lines in groups
                                     if group not in ("foot", "construction") for band in shapely.buffer(lines.tree.geometries, width / 2, cap_style="flat")])
        cls.rails = shapely.STRtree([line.buffer(1.3) for lines in ground.rail.values() for line in lines])
        cls.stands = [(r["name"], r["type"], Polygon(np.array(r["plan"]["outline"]) + spot)) for r, spot in cls.recipes]
        cls.stands += [(slug, "landmark", area) for slug, _, _, _, area in cls.marks]

    def taken(self, tree, shape):
        return shapely.union_all([tree.geometries[i] for i in tree.query(shape, "intersects")]).intersection(shape).area

    def test_nothing_blocks_a_road(self):
        bad = [(name, round(on)) for name, kind, shape in self.stands if (on := self.taken(self.roads, shape)) > max(6, (.1 if kind == "canopy" else .03) * shape.area)]
        self.assertEqual(bad, [])

    def test_only_platform_roofs_stand_over_rails(self):
        bad = [(name, round(on)) for name, kind, shape in self.stands if kind != "canopy" and (on := self.taken(self.rails, shape)) > 2]
        self.assertEqual(bad, [])

    def test_buildings_do_not_overlap(self):
        tree, bad = shapely.STRtree([shape for *_, shape in self.stands]), []
        for i, (name, _, shape) in enumerate(self.stands):
            bad += [(name, self.stands[k][0]) for k in tree.query(shape) if k != i and shape.intersection(self.stands[k][2]).area > .16 * shape.area]
        self.assertEqual(bad, [])

    def test_no_shophouse_is_unusually_long(self):
        bad = [(name, round(long)) for name, kind, shape in self.stands if kind == "shophouse" and (long := rectangle(shape)[0]) > 50]
        self.assertEqual(bad, [])

    def test_every_landmark_has_a_place_in_the_game(self):
        import json
        world = {"/places/" + p["slug"] for p in json.loads((city.ROOT / "web/Data/world.json").read_text())["places"]}
        world |= {"/buildings/" + b["slug"] for b in json.loads((city.ROOT / "web/Data/buildings.json").read_text())}
        self.assertEqual([m[0] for m in self.marks if m[3] not in world], [])


class Rules(unittest.TestCase):
    """plots.py, on a made-up street: a road and a railway, both running east."""

    def setUp(self):
        class Lines:
            def __init__(self, *lines):
                self.tree = shapely.STRtree(list(lines))
        drawing = type("Drawing", (), {"roads": {0: [((5, "main", 8, False), Lines(LineString([(0, 0), (400, 0)])))]}})
        ground = type("Ground", (), {"rail": {"main": [LineString([(0, 100), (400, 100)])]}, "sea": box(0, 5000, 1, 5001)})
        self.plots = Plots(ground, drawing)

    def add(self, shape, tags=None, floors=0, tall=0):
        self.plots.add("w1", shape, {"building": "yes", **(tags or {})}, floors, tall)
        return self.plots.out

    def test_a_building_on_a_road_is_cut_back(self):
        (plot,) = self.add(box(100, 2, 112, 18))
        self.assertGreater(plot.shape.bounds[1], 4)

    def test_a_building_mostly_on_a_road_is_left_out(self):
        self.assertEqual(self.add(box(100, -4, 110, 5)), [])
        self.assertEqual(len(self.plots.left_out), 1)

    def test_a_roof_over_tracks_is_a_platform_roof(self):
        (plot,) = self.add(box(100, 95, 250, 105))
        self.assertEqual(plot.kind, "canopy")

    def test_a_bus_station_keeps_off_the_road(self):
        self.assertTrue(all(p.kind != "canopy" and p.shape.bounds[1] > 4 for p in self.add(box(100, -2, 160, 28), {"public_transport": "station", "name": "Bus station"})))

    def test_a_long_block_by_the_railway_is_a_row_of_sheds(self):
        sheds = self.add(box(100, 108, 260, 124))
        self.assertEqual({p.kind for p in sheds}, {"warehouse"})
        self.assertGreater(len(sheds), 3)
        self.assertAlmostEqual(sum(p.shape.area for p in sheds), 160 * 16, delta=1)

    def test_a_long_unknown_block_is_a_row_of_shophouses(self):
        shops = self.add(box(100, 30, 180, 42))
        self.assertEqual({p.kind for p in shops}, {"shophouse"})
        self.assertGreater(len(shops), 7)

    def test_a_tower_block_is_a_grand_building(self):
        (plot,) = self.add(box(100, 20, 140, 50), floors=30)
        self.assertEqual(plot.kind, "grand")
        self.assertLessEqual(plot.more["height"]["floors"], 5)

    def test_the_larger_of_two_on_the_same_ground_stays(self):
        self.plots.out = [Plot("small", box(0, 0, 10, 10)), Plot("large", box(5, 0, 40, 10)), Plot("beside", box(40, 0, 50, 10))]
        self.plots.finish()
        self.assertEqual([p.name for p in self.plots.out], ["large", "beside"])


if __name__ == "__main__":
    unittest.main()

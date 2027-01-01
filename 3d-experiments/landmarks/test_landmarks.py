"""python3 test_landmarks.py            (from this folder; takes a few seconds)"""
import json
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import make

RULES = json.loads((make.OUT.parent.parent / "library" / "materials.json").read_text())


def measure(job):
    slug, level, plot = job
    mesh = make.build(slug, level, plot)
    low, high = mesh.bounds()
    pieces = [p for group in mesh.pieces.values() for p in group]
    sound = all(np.isfinite(np.asarray(p[i], float)).all() for p in pieces for i in range(4)) and all(len(p[4]) == 0 or np.max(p[4]) < len(p[0]) for p in pieces)
    return (slug, level), {"low": low, "high": high, "triangles": mesh.triangle_count(), "materials": set(mesh.pieces), "sound": sound}


class Landmarks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import layouts
        found = layouts.map_buildings()
        with ProcessPoolExecutor(6) as pool:
            cls.models = dict(pool.map(measure, [(slug, level, make.plot_for(slug, found)) for slug in make.LANDMARKS for level in make.LEVELS]))

    def each(self):
        for (slug, level), model in self.models.items():
            with self.subTest(slug, level=level):
                yield slug, level, model

    def test_numbers_are_sound(self):
        for _, _, model in self.each():
            self.assertTrue(model["sound"])

    def test_stands_on_the_ground(self):
        for _, _, model in self.each():
            self.assertLess(abs(model["low"][2]), .6)

    def test_far_is_light_and_the_same_size(self):
        for slug in make.LANDMARKS:
            near, far = self.models[slug, "near"], self.models[slug, "far"]
            with self.subTest(slug):
                self.assertLess(far["triangles"], 32000)
                self.assertLess(far["triangles"], .5 * near["triangles"])
                self.assertLess(np.abs(np.concatenate([near["low"] - far["low"], near["high"] - far["high"]])).max(), 2.5)

    def test_near_is_light_enough_for_a_phone(self):
        for _, level, model in self.each():
            self.assertLess(model["triangles"], 240000)

    def test_every_material_has_pictures(self):
        known = set(RULES["surfaces"]) | {name for group in RULES.values() if isinstance(group, dict) for name in group}
        for _, _, model in self.each():
            self.assertEqual({m for m in model["materials"] if m not in known and not any(m.startswith(k) for k in ("trim", "stain", "kit", "grand"))}, set())


if __name__ == "__main__":
    unittest.main()

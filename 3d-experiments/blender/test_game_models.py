"""python3 test_game_models.py            (from this folder): checks the files that the game gets"""
import json
import struct
import unittest
from pathlib import Path

import numpy as np

MODELS = Path(__file__).resolve().parent.parent / "viewer" / "models"
MOST = {"near": 5000, "mid": 2000, "far": 500}                # triangles
SIDE = {"near": 1024, "mid": 512, "far": 256}                 # pixels
SIZES = {5120: np.int8, 5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}


class Model:
    def __init__(self, file):
        raw = file.read_bytes()
        long = struct.unpack("<I", raw[12:16])[0]
        self.head, self.data = json.loads(raw[20:20 + long]), raw[28 + long:]
        self.solid, self.flag = (m["primitives"][0] for m in self.head["meshes"])

    def view(self, i):
        v = self.head["bufferViews"][i]
        return self.data[v["byteOffset"]:v["byteOffset"] + v["byteLength"]], v.get("byteStride")

    def read(self, i):
        a = self.head["accessors"][i]
        raw, stride = self.view(a["bufferView"])
        kind, wide = SIZES[a["componentType"]], {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
        return np.frombuffer(raw, kind).reshape(-1, (stride or wide * kind().nbytes) // kind().nbytes)[:a["count"], :wide]

    def triangles(self):
        return [self.read(p["indices"]).size // 3 for p in (self.solid, self.flag)]


class GameModels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = json.loads((MODELS / "index.json").read_text())["buildings"]
        cls.models = {(name, level): Model(MODELS / f"{name}-{level}.glb") for name in names for level in MOST}

    def each(self):
        for (name, level), model in self.models.items():
            with self.subTest(name, level=level):
                yield level, model

    def test_light_enough(self):
        for level, model in self.each():
            self.assertLess(sum(model.triangles()), MOST[level])

    def test_corners_are_used_and_exist(self):
        for _, model in self.each():
            for part in (model.solid, model.flag):
                self.assertEqual(set(model.read(part["indices"]).ravel()), set(range(len(model.read(part["attributes"]["POSITION"])))))

    def test_pictures_stay_compressed_and_get_smaller_with_distance(self):
        for level, model in self.each():
            for image in model.head["images"]:
                raw, _ = model.view(image["bufferView"])
                self.assertEqual(raw[:12], b"\xabKTX 20\xbb\r\n\x1a\n")
                wide, high, _, _, _, levels = struct.unpack("<6I", raw[20:44])
                self.assertEqual((wide, high, levels), (SIDE[level], SIDE[level], int(np.log2(SIDE[level])) + 1))

    def test_flag_comes_back_to_where_it_began(self):
        for _, model in self.each():
            (sampler,), count = model.head["animations"][0]["samplers"], len(model.flag["targets"])
            amounts = model.read(sampler["output"]).reshape(-1, count)
            times = model.read(sampler["input"]).ravel()
            self.assertEqual(len(amounts), len(times))
            self.assertAlmostEqual(float(times[-1]), 4, 5)
            np.testing.assert_array_equal(amounts[0], amounts[-1])
            at = model.read(model.flag["attributes"]["POSITION"]) + np.tensordot(amounts, [model.read(t["POSITION"]) for t in model.flag["targets"]], 1)
            steps = np.linalg.norm(np.diff(at, axis=0), axis=-1).max(1)
            self.assertLess(steps[-1], steps.max() * 1.01)    # no jump where it starts again
            self.assertGreater(steps.min(), .005)             # and it never stands still

    def test_all_distances_have_the_same_size(self):
        for (name, level), model in self.models.items():
            near, far = (m.read(m.solid["attributes"]["POSITION"]) for m in (self.models[name, "near"], model))
            with self.subTest(name, level=level):
                self.assertLess(np.abs(np.concatenate([near.min(0) - far.min(0), near.max(0) - far.max(0)])).max(), .25)
                self.assertLess(np.abs(near.min(0)[[0, 2]] + near.max(0)[[0, 2]]).max(), .1)       # and its middle in the middle


if __name__ == "__main__":
    unittest.main()

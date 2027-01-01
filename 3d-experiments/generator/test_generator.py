"""python3 -m unittest            (from this folder; takes a few seconds)"""
import copy
import json
import math
import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

import geometry as geo
import layouts
from building import PARTS, TRIMS, Building, facts
from recipe import SCHEMA, TYPES, BadRecipe, check, fill

HERE = Path(__file__).resolve().parent
OUTLINES = {
    "square": [(0, 0), (9, 0), (9, 9), (0, 9)],
    "long": [(0, 0), (30, 0), (30, 12), (0, 12)],
    "L": [(0, 0), (20, 0), (20, 8), (9, 8), (9, 18), (0, 18)],
    "T": [(0, 0), (8, 0), (8, 4), (20, 4), (20, 14), (-12, 14), (-12, 4), (0, 4)],
    "U": [(0, 0), (6, 0), (6, 10), (18, 10), (18, 0), (24, 0), (24, 18), (0, 18)],
    "skewed": [(0, 0), (14, 1), (12, 9), (3, 11)],
    "stepped": [(0, 0), (12, 0), (12, 1), (20, 1), (20, 10), (0, 10)],
    "clockwise": [(0, 14), (17, 14), (17, 0), (0, 0)],
}


def recipe(outline="long", kind="civic", **more):
    return {"schemaVersion": 1, "type": kind, "plan": {"outline": [list(p) for p in OUTLINES[outline]]}, **more}


def opened(data):
    """The JSON part and the arrays of a .glb file."""
    magic, version, size = struct.unpack("<4sII", data[:12])
    assert (magic, version, size) == (b"glTF", 2, len(data))
    long = struct.unpack("<I", data[12:16])[0]
    head, body = json.loads(data[20:20 + long]), data[28 + long:]
    kinds = {5126: "<f4", 5123: "<u2", 5125: "<u4", 5120: "i1", 5121: "u1"}

    def array(i):
        a = head["accessors"][i]
        v = head["bufferViews"][a["bufferView"]]
        wide, kind = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]], np.dtype(kinds[a["componentType"]])
        step = v.get("byteStride", wide * kind.itemsize)
        rows = np.frombuffer(body, "u1", step * a["count"], v["byteOffset"]).reshape(a["count"], step)
        return np.ascontiguousarray(rows[:, :wide * kind.itemsize]).view(kind)
    return head, array


class Roofs(unittest.TestCase):
    def test_every_roof_covers_its_outline_once(self):
        for name, points in OUTLINES.items():
            ring = geo.ring(points)
            shape = geo.Outline(ring, [geo.Wall(key=str(i)) for i in range(len(ring))])
            for limit in (None, 2.5):
                with self.subTest(outline=name, limit=limit):
                    faces, flat = geo.roof(shape, limit=limit)
                    parts = [f.area for f in faces] + ([flat] if flat is not None else [])
                    self.assertLess(unary_union(parts).symmetric_difference(shape.polygon()).area, .15)
                    self.assertAlmostEqual(sum(p.area for p in parts), shape.polygon().area, delta=.4)

    def test_tidying_squares_up_a_rough_drawing(self):
        points = geo.tidy([(0, 0), (10, .4), (10.1, .6), (9.6, 8), (4, 7.9), (3.9, 8.4), (-.3, 8.1)])
        self.assertEqual(len(points), 4)
        for a, b, c in zip(points[-1:] + points[:-1], points, points[1:] + points[:1]):
            self.assertAlmostEqual(geo.dot(geo.unit(a, b), geo.unit(b, c)), 0, places=6)


class Recipes(unittest.TestCase):
    def test_mistakes_are_named(self):
        for change, words in (({"type": "castle"}, "castle"), ({"roof": {"pitch": 80}}, "roof.pitch"), ({"colour": 1}, "colour"), ({"schemaVersion": 2}, "schemaVersion")):
            with self.subTest(change=change), self.assertRaisesRegex(BadRecipe, words):
                check({**recipe(), **change})
        crossed, wrong = recipe(), recipe()
        crossed["plan"]["outline"] = [[0, 0], [9, 9], [9, 0], [0, 9]]
        wrong["plan"]["shared"] = [9]
        for bad, words in ((crossed, "cross"), (wrong, "no wall 9")):
            with self.assertRaisesRegex(BadRecipe, words):
                check(bad)

    def test_what_is_asked_for_is_kept(self):
        full = fill(recipe(style="dutch", tower="clock", verandah={"depth": 3.3}))
        self.assertEqual((full["style"], full["tower"], full["verandah"]["depth"]), ("dutch", "clock", 3.3))

    def test_defaults_are_complete_and_valid_for_every_type_style_and_seed(self):
        for kind in SCHEMA["properties"]["type"]["enum"]:
            self.assertIn(kind, TYPES)
            for style in SCHEMA["properties"]["style"]["enum"]:
                for seed in range(12):
                    full = fill(recipe(kind=kind, style=style, seed=seed))
                    missing = set(SCHEMA["properties"]) - set(full) - {"place"}
                    self.assertFalse(missing)

    def test_schema_names_only_parts_that_exist(self):
        def names(node):
            if isinstance(node, dict):
                yield from (v for v in node.get("enum", []) if isinstance(v, str))
                for v in node.values():
                    yield from names(v)
        known = set(PARTS) | set(TRIMS)
        for name in names(SCHEMA):
            if name.split("-")[0] in ("window", "door", "column", "railing"):
                self.assertIn(name, known)


class Buildings(unittest.TestCase):
    def test_every_type_stands_on_every_outline(self):
        materials = json.loads((HERE.parent / "viewer" / "library" / "materials.json").read_text())
        known = {"kit", "trim", *materials["surfaces"], *materials["stains"], *materials["cutouts"]}
        for kind in ("civic", "shophouse", "bungalow"):
            for name in OUTLINES:
                for floors, seed in ((1, 1), (2, 2), (3, 3), (2, 4)):
                    with self.subTest(kind=kind, outline=name, floors=floors, seed=seed):
                        full = fill(recipe(name, kind, seed=seed, height={"floors": floors}))
                        near, far = Building(full), Building(full, "far")
                        self.assertLess(far.mesh.triangle_count(), near.mesh.triangle_count() * .5)
                        self.assertLessEqual(set(near.mesh.pieces) | set(far.mesh.pieces), known)
                        low, high = near.mesh.bounds()
                        self.assertGreaterEqual(low[2], -.01)
                        self.assertLess(high[2], near.top + 18)
                        self.assertLess(max(high[0] - low[0] - near.size[0], high[1] - low[1] - near.size[1]), 5.5)     # steps and eaves only

    def test_every_parameter_does_something(self):
        """Each allowed value, or both ends of a range, must give a different building on at least one of these."""
        town = {"verandah": {"kind": "columns", "floors": 1, "above": "rooms"}, "portico": {"columns": 0}, "tower": "none", "height": {"floors": 3}, "condition": "good"}
        bases = [recipe("long", "civic", style="british", roof={"shape": "parapet"}, **town), recipe("long", "shophouse", style="dutch", roof={"shape": "hip"}, **town),
                 recipe("long", "civic", style="dutch", **{**town, "verandah": {"kind": "columns", "floors": 2, "above": "rooms"}, "roof": {"shape": "hip"}, "height": {"floors": 2}}),
                 recipe("long", "civic", style="british", **{**town, "verandah": {"kind": "none"}, "portico": {"columns": 4, "floors": 1}, "roof": {"shape": "hip"}})]
        bases[0]["plan"]["courts"] = [[[11, 5.5], [19, 5.5], [19, 8.5], [11, 8.5]]]

        def print_of(asked):
            pieces = Building(fill(asked)).mesh.pieces
            return hash(tuple((m, *(a.tobytes() for p in pieces[m] for a in p)) for m in sorted(pieces)))

        def values(s):
            s = SCHEMA["$defs"][s["$ref"].split("/")[-1]] if "$ref" in s else s
            if "enum" in s:
                return s["enum"]
            if s["type"] == "boolean":
                return [True, False]
            if s["type"] in ("number", "integer"):
                return [s["minimum"], s["maximum"]]
            return ["#aa3322", "#2233aa"] if s["type"] == "string" else [[], *([v] for v in s["items"]["enum"])]

        leaves = [((n,), s) for n, s in SCHEMA["properties"].items() if s.get("type") != "object" and n not in ("schemaVersion", "name", "seed", "type")]
        leaves += [((g, n), s) for g, o in SCHEMA["properties"].items() if o.get("type") == "object" and g not in ("plan", "place") for n, s in o["properties"].items()]
        for path, s in leaves:
            with self.subTest(parameter=".".join(path)):
                wanted, best = values(s), 0
                for base in bases:
                    looks = set()
                    for value in wanted:
                        asked = copy.deepcopy(base)
                        if len(path) == 1:
                            asked[path[0]] = value
                        else:
                            asked.setdefault(path[0], {})[path[1]] = value
                        looks.add(print_of(asked))
                    best = max(best, len(looks))
                    if best == len(wanted):
                        break
                self.assertEqual(best, len(wanted), wanted)

    def test_same_recipe_same_file(self):
        full = fill(recipe(seed=5))
        first, second = [(lambda b: b.mesh.glb("x", facts(b)))(Building(copy.deepcopy(full))) for _ in range(2)]
        self.assertEqual(first, second)
        other = Building(fill(recipe(seed=6)))
        self.assertNotEqual(first, other.mesh.glb("x", facts(other)))

    def test_the_file_is_sound(self):
        b = Building(fill(recipe("U", seed=3)))
        head, array = opened(b.mesh.glb("hall", facts(b)))
        total = 0
        for p in head["meshes"][0]["primitives"]:
            at, normal, uv, colour = (array(p["attributes"][k]) for k in ("POSITION", "NORMAL", "TEXCOORD_0", "COLOR_0"))
            index = array(p["indices"]).ravel()
            self.assertTrue(len(at) == len(normal) == len(uv) == len(colour))
            self.assertLess(index.max(), len(at))
            self.assertTrue(np.isfinite(at).all() and np.isfinite(uv).all())
            np.testing.assert_allclose(np.linalg.norm(normal / 127, axis=1), 1, atol=.03)
            # Triangles must face the way their normals say, or the game would cull them.
            a, b_, c = (at[index[i::3]] for i in range(3))
            face = np.cross(b_ - a, c - a)
            big = np.linalg.norm(face, axis=1) > 1e-4
            agree = np.einsum("ij,ij->i", face, normal[index[0::3]] / 127)[big] > 0
            self.assertGreater(agree.mean(), .985, head["materials"][p["material"]]["name"])
            total += len(index) // 3
        self.assertEqual(total, head["nodes"][0]["extras"]["triangles"])

    def test_shared_walls_stay_blank(self):
        plan = {"outline": [[0, 0], [8, 0], [8, 16], [0, 16]], "shared": [1, 3]}
        b = Building(fill({"schemaVersion": 1, "type": "shophouse", "seed": 1, "plan": plan, "verandah": {"kind": "none"}}))
        at = np.concatenate([p[0] for p in b.mesh.pieces["kit"]])
        inside = (at[:, 1] > -7) & (at[:, 1] < 7) & (at[:, 2] < b.top)
        self.assertFalse(((np.abs(at[:, 0]) > 3.99) & inside).any())

    def test_verandahs_and_porticoes_give_way_to_a_yard(self):
        for more in ({"verandah": {"kind": "columns", "sides": ["front", "side", "rear", "court"], "depth": 5}}, {"portico": {"columns": 4, "depth": 6}, "verandah": {"kind": "arcade", "depth": 5}}):
            asked = recipe("long", "civic", style="british", **more)
            asked["plan"]["courts"] = [[[11, 4.5], [19, 4.5], [19, 7.5], [11, 7.5]]]
            for roof in ("hip", "gable", "parapet"):
                with self.subTest(roof=roof, **more):
                    self.assertGreater(Building(fill({**asked, "roof": {"shape": roof}})).mesh.triangle_count(), 500)

    def test_wall_height_is_kept(self):
        self.assertAlmostEqual(Building(fill(recipe(height={"floors": 3, "walls": 11.5}))).top, 11.5, places=3)

    def test_textures_exist(self):
        library = HERE.parent / "viewer" / "library"
        materials = json.loads((library / "materials.json").read_text())
        for name in ["kit", "trim", *materials["surfaces"], *materials["stains"]]:
            for kind in ("base", "normal", "orm"):
                self.assertTrue((library / f"{name}_{kind}.{'avif' if kind == 'normal' else 'webp'}").exists(), f"{name}_{kind}")


class StreetThings(unittest.TestCase):
    def test_every_one_has_three_ever_lighter_versions(self):
        library = HERE.parent / "viewer" / "library"
        data = (library / "props.glb").read_bytes()
        file = json.loads(data[20:20 + int.from_bytes(data[12:16], "little")])
        count = {n["name"]: sum(file["accessors"][p["indices"]]["count"] // 3 for p in file["meshes"][n["mesh"]]["primitives"]) for n in file["nodes"]}
        models = json.loads((HERE.parent / "library" / "models" / "models.json").read_text())
        self.assertEqual(set(count), {f"{name}-{level}" for name in models for level in ("near", "mid", "far")})
        for name, m in models.items():
            near, mid, far = (count[f"{name}-{level}"] for level in ("near", "mid", "far"))
            self.assertLessEqual(near, m["triangles"] * 1.05, name)
            self.assertLess(mid, near * .75, name)
            self.assertLessEqual(far, min(mid, 200), name)
        for kind in ("base.webp", "normal.avif", "orm.webp"):
            self.assertTrue((library / f"props_{kind}").exists(), kind)


class Layouts(unittest.TestCase):
    def test_drawing_to_scale(self):
        made = layouts.from_svg(HERE / "drawings" / "corner-shop.svg")[0]
        check(made)
        plan = made["plan"]
        self.assertAlmostEqual(Polygon(plan["outline"]).area, 16 * 14 - 5 * 4, places=2)
        self.assertEqual((len(plan["front"]), len(plan["shared"])), (2, 1))
        self.assertAlmostEqual(np.ptp(np.array(layouts.from_svg(HERE / "drawings" / "corner-shop.svg", width=8)[0]["plan"]["outline"])[:, 0]), 8, places=2)

    def test_photographed_sketch(self):
        made = layouts.from_sketch(HERE / "drawings" / "bungalow-sketch.jpg", 24)[0]
        check(made)
        points = np.array(made["plan"]["outline"])
        self.assertEqual(len(points), 8)                                                  # a U, whatever is drawn inside it
        self.assertAlmostEqual(np.ptp(points[:, 0]), 24, delta=.8)

    def test_map_coordinates(self):
        lat, lon, turn = 6.9345, 79.8428, math.radians(30)
        corners = [(-10, -6), (10, -6), (10, 6), (-10, 6)]
        e, n = layouts.wgs84_to_utm44(lat, lon)
        spun = [layouts.utm44_to_wgs84(e + x * math.cos(turn) - y * math.sin(turn), n + x * math.sin(turn) + y * math.cos(turn)) for x, y in corners]
        ring = [[b, a] for a, b in spun]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "one.geojson"
            path.write_text(json.dumps({"type": "Feature", "properties": {"name": "One House", "front": 0, "building:levels": "2"}, "geometry": {"type": "Polygon", "coordinates": [ring + ring[:1]]}}))
            made = layouts.from_geojson(path)[0]
        check(made)
        self.assertEqual((made["name"], made["height"]["floors"]), ("one-house", 2))
        self.assertAlmostEqual(Polygon(made["plan"]["outline"]).area, 240, delta=1)
        self.assertAlmostEqual(made["place"]["bearing"], 150, delta=.2)                  # wall 0 faced south, 180, then turned 30 to the left
        self.assertAlmostEqual(made["place"]["lat"], lat, places=5)
        self.assertAlmostEqual(made["place"]["lon"], lon, places=5)

    def test_openstreetmap(self):
        made = layouts.from_osm(["r3524649"])[0]                                          # the Old Dutch Hospital has a yard
        check(made)
        self.assertEqual((made["name"], len(made["plan"]["courts"]), made["height"]["floors"]), ("old-dutch-hospital", 1, 1))

    def test_a_model_goes_back_to_its_place(self):
        for name in ("w1164774105", "w1552350257", "r3524649"):
            made = layouts.from_osm([name])[0]
            known = facts(Building(fill(made), "far"))
            e, n = layouts.wgs84_to_utm44(known["place"]["lat"], known["place"]["lon"])
            turn = math.radians(180 - known["place"]["bearing"])                          # unturned, a model faces south
            back = [(e + x * math.cos(turn) - y * math.sin(turn), n + x * math.sin(turn) + y * math.cos(turn)) for x, y in known["footprint"]]
            real = Polygon(layouts.map_buildings()[name][0].exterior)
            self.assertLess(Polygon(back).symmetric_difference(real).area, .06 * real.area, name)


class Examples(unittest.TestCase):
    def test_recipes_and_their_budget(self):
        for path in sorted((HERE / "recipes").glob("*.json")):
            with self.subTest(recipe=path.name):
                full = fill(json.loads(path.read_text()))
                near, far = Building(full).mesh.triangle_count(), Building(full, "far").mesh.triangle_count()
                walls = Polygon(full["plan"]["outline"], full["plan"].get("courts", [])).length * full["height"]["floors"]
                self.assertLess(near, 36 * walls)                                         # triangles for each metre of wall on each floor
                self.assertLess(far, 7 * walls)

    def test_parameters_page_is_up_to_date(self):
        import generate
        self.assertEqual((HERE / "docs" / "parameters.md").read_text(), generate.parameters())


if __name__ == "__main__":
    unittest.main()

"""Runs the whole agent in a copy of the project's data, with stand-ins for OpenRouter and the
photo sites, so it costs nothing and needs no network.

    python3 tests/test_asset_agent.py
"""
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
import openrouter  # noqa: E402
import photos      # noqa: E402
import slots       # noqa: E402

spec = importlib.util.spec_from_file_location("agent", ROOT / "scripts" / "asset-agent.py")
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)

SLOT = """---
name: Test Hall
kind: landmark
about: A hall for testing
height: 14
corners: 6.9304341 79.8418619, 6.9301103 79.8418136, 6.9300448 79.8422526, 6.9303686 79.8423009
---
"""
BRIEF = {"references": [2, 1], "looks": "A white hall with a red roof and tall windows.", "starboard": "The long back wall with six windows.",
         "larboard": "The entrance front with a porch.", "unsure": "The back is a guess."}


class OpenRouter:
    """Plays the text model from a script, and paints the block of the template red."""

    def __init__(self, turns, verdicts=()):
        self.turns, self.verdicts, self.sent = list(turns), list(verdicts), []

    def __call__(self, path, body=None):
        if path.endswith("/endpoints"):
            return {"endpoints": [{"supported_parameters": {"aspect_ratio": {"values": ["1:1", "4:3", "3:4", "16:9", "auto"]},
                                                            "resolution": {"values": ["1K"]}, "input_references": {"max": 14}}}]}
        self.sent.append((path, json.loads(json.dumps(body))))
        if path == "/images":
            template = pictures(body["input_references"])[0]
            block = ImageChops.difference(template, Image.new("RGB", template.size, template.getpixel((0, 0)))).convert("L").point(lambda v: 255 * (v > 40))
            template.paste((170, 60, 50), mask=block)
            data = io.BytesIO()
            template.resize((round(template.width * 1.3), round(template.height * 1.3))).save(data, "PNG")
            return {"data": [{"b64_json": openrouter.base64.b64encode(data.getvalue()).decode()}], "usage": {"cost": .04}}
        if body["tools"] == [agent.VERDICT]:
            calls = [("verdict", self.verdicts.pop(0) if self.verdicts else {"good": True, "correction": ""})]
        else:
            calls = self.turns.pop(0)
        return {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
            {"id": f"call{i}", "type": "function", "function": {"name": n, "arguments": a if isinstance(a, str) else json.dumps(a)}} for i, (n, a) in enumerate(calls)]}}],
            "usage": {"cost": .01}}

    def painted(self):
        return [body for path, body in self.sent if path == "/images"]


def pictures(parts):
    return [Image.open(io.BytesIO(openrouter.base64.b64decode(p["image_url"]["url"].split(",")[1]))).convert("RGB") for p in parts if p["type"] == "image_url"]


def photo(name):
    return {"title": name, "about": "", "url": f"https://photos.example/{name}", "page": f"https://photos.example/{name}.html", "licence": "CC BY 4.0", "credit": "A. Person"}


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        for folder in ("scripts", "web/Data", "data/assets"):
            shutil.copytree(ROOT / folder, self.root / folder)
        paths = {"ROOT": self.root, "SLOTS": self.root / "data/slots", "ASSETS": self.root / "data/assets", "DATA": self.root / "web/Data", "IMAGES": self.root / "web/wwwroot/sprites"}
        paths["SLOTS"].mkdir()
        (paths["SLOTS"] / "test-hall.md").write_text(SLOT)
        for name, value in paths.items():
            self.use(slots, name, value)
        self.use(agent, "SLOTS", paths["SLOTS"])
        self.use(photos, "search", lambda words: [photo("front"), photo("side"), photo("gone")])
        self.use(photos, "load", lambda p, size=1024: None if p["title"] == "gone" else Image.new("RGB", (640, 480), "tan"))
        self.use(openrouter.os, "environ", {**openrouter.os.environ, "OPENROUTER_API_KEY": "test-key"})
        self.work = paths["SLOTS"] / "work" / "test-hall"

    def use(self, module, name, value):
        patcher = patch.object(module, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_agent(self, service, *flags):
        out = io.StringIO()
        with patch.object(openrouter, "request", service), patch.object(sys, "argv", ["asset-agent.py", "test-hall", *flags]), redirect_stdout(out):
            agent.main()
        return out.getvalue()

    TURNS = [[("search_photos", {"words": "Test Hall"})], [("look_closer", {"numbers": [1, 2, 99]})], [("hand_in", BRIEF)]]

    def test_it_researches_paints_both_sides_and_puts_them_on_the_map(self):
        service = OpenRouter(self.TURNS)
        out = self.run_agent(service)
        self.assertIn("done: 2 photos used, cost $0.13. Unsure: The back is a guess.", out)

        building = json.loads((self.root / "web/Data/buildings.json").read_text())[-1]
        self.assertEqual(("test-hall", True, 14), (building["slug"], building["landmark"], building["height"]))
        for side, sprites in json.loads((self.root / "web/Data/sprites.json").read_text()).items():
            self.assertIn("test-hall", sprites, side)
            self.assertTrue((self.root / f"web/wwwroot/sprites/{side}/test-hall.webp").exists())
        # What it wrote is kept where it can be edited, and the photos with where they are from.
        self.assertEqual(BRIEF["looks"].rstrip("."), slots.read_slot("test-hall")["prompt"])
        self.assertEqual(["side", "front"], [r["title"] for r in json.loads((self.work / "references.json").read_text())])

    def test_the_painter_gets_the_slot_the_photos_and_the_other_side(self):
        self.use(agent, "place", lambda *_: None)       # tested above, and slow
        service = OpenRouter(self.TURNS)
        self.run_agent(service)
        first, second = service.painted()
        self.assertEqual([3, 4], [len(first["input_references"]), len(second["input_references"])])      # template, (first painting,) 2 photos
        template = pictures(first["input_references"])[0]
        width, height = map(int, first["aspect_ratio"].split(":"))
        self.assertAlmostEqual(width / height, template.width / template.height, places=2)
        # The front faces west, which starboard sees, so that side is painted first.
        self.assertIn(BRIEF["starboard"], first["prompt"])
        self.assertIn(BRIEF["larboard"], second["prompt"])
        self.assertIn("opposite side", second["prompt"])

    def test_the_painting_lands_exactly_on_the_slot(self):
        self.run_agent(OpenRouter(self.TURNS))
        entry = next(s for s in json.loads((self.root / "data/assets/sprites.json").read_text()) if s["name"] == "test-hall")
        corners, shape, _ = slots.lay_out(slots.read_slot("test-hall"))
        alpha = Image.open(self.root / "data/assets" / entry["file"]).getchannel("A").point(lambda a: 255 * (a > 128))
        left, _, right, bottom = alpha.getbbox()
        across = [(e - n) * agent.ACROSS * entry["scale"] + entry["anchor"][0] for e, n in corners]
        down = [-(e + n) * agent.UP * entry["scale"] + entry["anchor"][1] for e, n in corners]
        for painted, meant in ((left, min(across)), (right, max(across)), (bottom, max(down))):
            self.assertAlmostEqual(painted, meant, delta=4)

    def test_a_bad_painting_is_corrected_once(self):
        self.use(agent, "place", lambda *_: None)       # tested above, and slow
        service = OpenRouter(self.TURNS, [{"good": False, "correction": "Turn it to match the block."}, {"good": True, "correction": ""}])
        self.run_agent(service)
        prompts = [body["prompt"] for body in service.painted()]
        self.assertEqual([False, True, False], ["Turn it to match the block." in p for p in prompts])

    def test_research_is_kept_until_the_slot_changes(self):
        self.use(agent, "place", lambda *_: None)       # tested above, and slow
        self.run_agent(OpenRouter(self.TURNS))
        again = OpenRouter([])
        self.assertIn("research from last time", self.run_agent(again))
        self.assertEqual(3, len(again.painted()[0]["input_references"]))
        path = slots.SLOTS / "test-hall.md"
        path.write_text(path.read_text().replace("red roof", "blue roof"))
        self.assertIn("Reading about the place", self.run_agent(OpenRouter(self.TURNS)))
        self.assertIn("blue roof", path.read_text())            # never writes over a prompt that is there

    def test_mistakes_of_the_model_are_answered_and_not_fatal(self):
        service = OpenRouter([[("search_photos", "{broken")], [("no_such_tool", {})], [("photos_on_page", {"url": "http://127.0.0.1:5090/studio"})],
                              [("hand_in", {**BRIEF, "references": [7]})], *self.TURNS])
        self.run_agent(service, "--brief-only")
        answers = [m["content"] for m in service.sent[-1][1]["messages"] if m["role"] == "tool"]
        self.assertIn("not a public address", answers[2])
        self.assertIn("'references' must be", answers[3])
        self.assertEqual([], service.painted())

    def test_it_stops_at_the_budget_and_leaves_the_map_alone(self):
        before = (self.root / "web/Data/buildings.json").read_text()
        with self.assertRaises(SystemExit) as stopped:
            self.run_agent(OpenRouter(self.TURNS), "--budget", "0.05")
        self.assertIn("budget is $0.05", str(stopped.exception))
        self.assertEqual(before, (self.root / "web/Data/buildings.json").read_text())

    def test_without_a_key_it_says_what_to_do(self):
        self.use(openrouter.os, "environ", {})
        self.use(openrouter, "ENV", self.root / ".env")
        with self.assertRaises(SystemExit) as stopped:
            self.run_agent(OpenRouter([]))
        self.assertIn(".env", str(stopped.exception))
        (self.root / ".env").write_text("OTHER=1\nOPENROUTER_API_KEY='abc'\n")
        self.assertEqual("abc", openrouter.key())

    def test_settings_come_from_flags_then_the_environment_then_the_file(self):
        self.use(openrouter, "ENV", self.root / ".env")
        (self.root / ".env").write_text("# mine\nASSET_BUDGET=0.05   # dollars\nASSET_TEXT_MODEL=file/text\nexport ASSET_IMAGE_MODEL=\"file/image\"\n")
        openrouter.os.environ["ASSET_IMAGE_MODEL"] = "environment/image"
        for name in ("ASSET_BUDGET", "ASSET_TEXT_MODEL"):
            openrouter.os.environ.pop(name, None)
        service = OpenRouter(self.TURNS)
        with self.assertRaises(SystemExit) as stopped:
            self.run_agent(service)
        self.assertIn("budget is $0.05", str(stopped.exception))
        self.assertEqual({"file/text", "environment/image"}, {body["model"] for _, body in service.sent})
        flagged = OpenRouter(self.TURNS)
        self.run_agent(flagged, "--budget", "1", "--text-model", "flag/text", "--brief-only", "--research")
        self.assertEqual({"flag/text"}, {body["model"] for _, body in flagged.sent})


if __name__ == "__main__":
    unittest.main()

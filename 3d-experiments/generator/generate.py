#!/usr/bin/env python3
"""Colonial buildings from recipes.

    python3 generate.py outline osm w1164774105           a recipe from the map; also geojson, svg and sketch
    python3 generate.py build recipes/*.json             models for the game and the viewer
    python3 generate.py build shop.json --seeds 1-8      variations
    python3 generate.py check recipes/*.json             only look for mistakes
    python3 generate.py docs                             rewrite docs/parameters.md from the schema
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from recipe import SCHEMA, TYPES, BadRecipe, check, fill

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "viewer" / "models" / "generated"


def numbers(text):
    """'1-4,9' to [1, 2, 3, 4, 9]"""
    out = []
    for part in text.split(","):
        low, _, high = part.partition("-")
        out += range(int(low), int(high or low) + 1)
    return out


def read(path):
    try:
        recipe = json.loads(Path(path).read_text())
    except json.JSONDecodeError as problem:
        raise BadRecipe(f"not JSON: {problem}")
    recipe.setdefault("name", Path(path).stem) if isinstance(recipe, dict) else None
    return recipe


def make(job):
    """Write both levels of one building. Runs in its own process."""
    from building import Building, facts
    recipe, out = job
    full = fill(recipe)
    entry = {"triangles": {}, "about": f"{full['style']} {full['type']}, seed {full['seed']}"}
    for level in ("near", "far"):
        b = Building(full, level)
        known = facts(b)
        (out / f"{full['name']}-{level}.glb").write_bytes(b.mesh.glb(full["name"], known))
        entry["triangles"][level] = known["triangles"]
    entry.update(plot=known["size"], top=known["top"], recipe=full, **({"place": known["place"]} if "place" in known else {}))
    return full["name"], entry


def build(args):
    jobs, bad = [], False
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for path in args.recipes:
        try:
            recipe = read(path)
            check(recipe)
        except BadRecipe as problem:
            print(f"{path}\n  " + str(problem).replace("\n", "\n  "), file=sys.stderr)
            bad = True
            continue
        for floors in args.floors or [None]:
            for seed in args.seeds or [None]:
                one = {**recipe}
                if floors:
                    one["height"] = {**{k: v for k, v in recipe.get("height", {}).items() if k != "walls"}, "floors": floors}
                    one["name"] += f"-{floors}f"
                if seed is not None:
                    one["seed"] = seed
                    one["name"] += f"-{seed}"
                jobs.append((one, out))
    if bad:
        return 1
    if len(jobs) > 3:
        with ProcessPoolExecutor(min(6, len(jobs))) as pool:
            done = list(pool.map(make, jobs, chunksize=2))
    else:
        done = [make(j) for j in jobs]
    index = out / "index.json"
    known = json.loads(index.read_text())["buildings"] if index.exists() and not args.clean else {}
    if args.clean:
        for old in out.glob("*.glb"):
            if old.name.rsplit("-", 1)[0] not in dict(done):
                old.unlink()
    known.update(done)
    index.write_text(json.dumps({"buildings": known}, indent=1) + "\n")
    for name, entry in done:
        print(f"{name:28} {entry['about']:32} near {entry['triangles']['near']:6} far {entry['triangles']['far']:5} triangles")
    return 0


def checks(args):
    bad = 0
    for path in args.recipes:
        try:
            fill(read(path))
        except BadRecipe as problem:
            bad += 1
            print(f"{path}\n  " + str(problem).replace("\n", "\n  "))
    print(f"{len(args.recipes) - bad} good, {bad} bad")
    return 1 if bad else 0


def outline(args):
    import layouts
    if args.kind == "osm":
        within = [float(v) for v in args.within.split(",")] if args.within else None
        if not within and not args.source:
            raise SystemExit("give an id such as w1164774105, or --within south,west,north,east")
        made = layouts.from_osm(args.source, within)
    else:
        if len(args.source) != 1:
            raise SystemExit("give one file")
        if args.kind == "geojson":
            made = layouts.from_geojson(args.source[0])
        elif args.kind == "svg":
            made = layouts.from_svg(args.source[0], args.scale, args.width)
        elif args.width:
            made = layouts.from_sketch(args.source[0], args.width)
        else:
            raise SystemExit("a sketch has no scale: add --width, the metres across the outline")
    taken, bad = set(), 0
    for recipe in made:
        if args.name and len(made) == 1:
            recipe["name"] = args.name
        if recipe["name"] in taken:
            recipe["name"] += "-" + layouts.slug(recipe["plan"]["source"].split(":")[-1])
        taken.add(recipe["name"])
        if args.type:
            recipe["type"] = args.type
        try:
            check(recipe)
        except BadRecipe as problem:
            bad += 1
            print(f"skipped {recipe['name']}: {problem}", file=sys.stderr)
            continue
        text = compact(recipe)
        if args.save:
            args.save.mkdir(parents=True, exist_ok=True)
            path = args.save / f"{recipe['name']}.json"
            if path.exists() and not args.force:
                print(f"{path} exists already; --force replaces it", file=sys.stderr)
                bad += 1
                continue
            path.write_text(text)
            print(path)
        else:
            print(text, end="")
    return 1 if bad and len(made) == bad else 0


def compact(recipe):
    """JSON with one corner list to a line."""
    import re
    text = json.dumps(recipe, indent=2, ensure_ascii=False)
    text = re.sub(r"\[\s+(-?[\d.]+),\s+(-?[\d.]+)\s+\]", r"[\1, \2]", text)
    text = re.sub(r"\[((?:\s*\[[^\[\]]*\],?)+)\s*\]", lambda m: "[" + re.sub(r"\s*\n\s*", " ", m.group(1)).strip() + "]", text)
    return re.sub(r"\[\s+((?:-?\d+,\s+)*-?\d+)\s+\]", lambda m: "[" + re.sub(r"\s+", " ", m.group(1)) + "]", text) + "\n"


def docs(args):
    path = HERE / "docs" / "parameters.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text(parameters())
    print(path)
    return 0


def parameters():
    """The schema and the defaults as tables."""
    def allowed(s):
        s = SCHEMA["$defs"][s["$ref"].split("/")[-1]] if "$ref" in s else s
        if "enum" in s:
            return ", ".join(f"`{v}`" for v in s["enum"])
        if "const" in s:
            return f"`{s['const']}`"
        if "oneOf" in s:
            return " or ".join(allowed(x) for x in s["oneOf"])
        if s.get("type") == "array":
            inner = s.get("items")
            return "list of points `[x, y]`" if s is SCHEMA["$defs"]["ring"] else "list of: " + allowed(inner) if isinstance(inner, dict) else "list"
        if s.get("type") == "boolean":
            return "`true`, `false`"
        if s.get("type") in ("number", "integer"):
            low, high = s.get("minimum"), s.get("maximum", s.get("exclusiveMaximum"))
            return ("whole number" if s["type"] == "integer" else "number") + (f", {low:g} to {high:g}" if high is not None else f" from {low:g}" if low else "")
        if "0-9a-f" in s.get("pattern", ""):
            return "`#rrggbb`"
        return "text"

    def usual(path):
        """What each type does if nothing is said."""
        out = []
        for kind in ("civic", "shophouse", "bungalow"):
            value = TYPES[kind]["any"]
            for key in path:
                value = value.get(key, {}) if isinstance(value, dict) else {}
            if value == {}:
                out.append("")
                continue
            if isinstance(value, dict) and "pick" in value:
                seen = []
                [seen.append(v) for v in value["pick"] if v not in seen]
                text = " / ".join(word(v) for v in seen)
            elif isinstance(value, dict) and "between" in value:
                text = "{:g} to {:g}".format(*value["between"])
            else:
                text = word(value)
            out.append(text)
        return out

    def word(v):
        return {True: "yes", False: "no"}.get(v, str(v)) if isinstance(v, bool) else "+".join(v) if isinstance(v, list) else str(v)

    top, groups = [], []
    for name, s in SCHEMA["properties"].items():
        (groups if s.get("type") == "object" else top).append((name, s))
    lines = ["# Parameters", "", "Made from `recipe.schema.json` and `types.json` by `python3 generate.py docs`. Do not edit.", "",
             "Only `schemaVersion`, `type` and `plan.outline` are required. The last three columns show what each type uses if you leave a parameter out; \"a / b\" and \"1 to 2\" are chosen by the seed. "
             "Styles change some of these: see `types.json`.", ""]

    def table(rows, prefix=()):
        lines.extend(["| Parameter | Values | Meaning | civic | shophouse | bungalow |", "|---|---|---|---|---|---|"])
        for name, s in rows:
            lines.append("| " + " | ".join([f"`{name}`", allowed(s), s.get("description", ""), *usual((*prefix, name))]) + " |")
        lines.append("")

    lines.extend(["## General", ""])
    table(top)
    for name, s in groups:
        lines.extend([f"## {name}", ""])
        if s.get("description"):
            lines.extend([s["description"], ""])
        table(s["properties"].items(), (name,))
    return "\n".join(lines).rstrip() + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    todo = parser.add_subparsers(required=True, metavar="command")
    p = todo.add_parser("build", help="make models from recipes")
    p.add_argument("recipes", nargs="+", type=Path)
    p.add_argument("--seeds", type=numbers, help="variations, such as 1-8 or 3,5")
    p.add_argument("--floors", type=numbers, help="the same at other heights, such as 1-3")
    p.add_argument("--out", type=Path, default=OUT, help="folder for the models (default: the viewer's)")
    p.add_argument("--clean", action="store_true", help="remove models made earlier")
    p.set_defaults(run=build)
    p = todo.add_parser("check", help="look for mistakes in recipes")
    p.add_argument("recipes", nargs="+", type=Path)
    p.set_defaults(run=checks)
    p = todo.add_parser("outline", help="make a recipe from a map or a drawing")
    p.add_argument("kind", choices=["osm", "geojson", "svg", "sketch"])
    p.add_argument("source", nargs="*", help="OpenStreetMap ids, or a file")
    p.add_argument("--within", help="osm: every building in south,west,north,east")
    p.add_argument("--scale", type=float, help="svg: metres to one drawing unit (default 1)")
    p.add_argument("--width", type=float, help="svg, sketch: metres across the outline")
    p.add_argument("--type", choices=SCHEMA["properties"]["type"]["enum"], help="kind of building (default: a guess)")
    p.add_argument("--name")
    p.add_argument("--save", type=Path, metavar="FOLDER", help="write files instead of printing")
    p.add_argument("--force", action="store_true", help="replace files that exist")
    p.set_defaults(run=outline)
    p = todo.add_parser("docs", help="rewrite docs/parameters.md")
    p.set_defaults(run=docs)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())

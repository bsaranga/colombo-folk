"""Reading a recipe: check it against the schema, then let the seed fill in what was left open."""
from __future__ import annotations

import copy
import json
import random
from pathlib import Path

import jsonschema
from shapely.geometry import Polygon

HERE = Path(__file__).resolve().parent
SCHEMA = json.loads((HERE / "recipe.schema.json").read_text())
TYPES = json.loads((HERE / "types.json").read_text())
CHECKER = jsonschema.Draft202012Validator(SCHEMA)


class BadRecipe(ValueError):
    """Says what is wrong and where, one problem a line."""


def merge(low, high):
    """`high` on top of `low`, key by key."""
    out = copy.deepcopy(low)
    for key, value in high.items():
        plain = isinstance(value, dict) and not {"pick", "between"} & set(value)
        out[key] = merge(out[key], value) if plain and isinstance(out.get(key), dict) else copy.deepcopy(value)
    return out


del TYPES["about"]
for kind in TYPES.values():                               # "like": what a type does not say comes from that one
    if "like" in kind:
        kind["any"] = merge(TYPES[kind["like"]]["any"], kind["any"])


def check(recipe):
    """Raise BadRecipe unless the recipe is sound."""
    problems = [f"{'.'.join(map(str, e.absolute_path)) or 'recipe'}: {e.message}" for e in sorted(CHECKER.iter_errors(recipe), key=lambda e: list(map(str, e.absolute_path)))]
    if not problems:
        plan = recipe["plan"]
        count, shape = len(plan["outline"]), Polygon(plan["outline"])
        front = plan.get("front", 0)
        fronts, shared = front if isinstance(front, list) else [front], plan.get("shared", [])
        if not shape.is_valid:
            problems.append("plan.outline: the walls cross each other")
        elif not 12 <= shape.area <= 12000:
            problems.append(f"plan.outline: covers {shape.area:.0f} m²; expected 12 to 12000 (is it in metres?)")
        for key, walls in (("front", fronts), ("shared", shared)):
            problems += [f"plan.{key}: there is no wall {w}; the outline has walls 0 to {count - 1}" for w in walls if w >= count]
        problems += [f"plan.shared: wall {w} is also the front" for w in set(fronts) & set(shared)]
        for i, court in enumerate(plan.get("courts", [])):
            if shape.is_valid and not (Polygon(court).is_valid and shape.buffer(-2).contains(Polygon(court))):
                problems.append(f"plan.courts.{i}: must lie inside the outline, at least 2 m from the walls")
    if problems:
        raise BadRecipe("\n".join(problems))


def choose(value, seed, path=""):
    """Settle every pick and between. Each choice depends only on the seed and its own name,
    so that adding a parameter later leaves existing buildings as they are."""
    if isinstance(value, dict):
        dice = random.Random(f"{seed}:{path}")
        if "pick" in value:
            return copy.deepcopy(dice.choice(value["pick"]))
        if "between" in value:
            return round(dice.uniform(*value["between"]), 2)
        return {k: choose(v, seed, f"{path}.{k}") for k, v in value.items()}
    return value


def fill(recipe):
    """The complete recipe: what was asked for, over the style's defaults, over the type's."""
    check(recipe)
    seed, kind = recipe.get("seed", 1), TYPES[recipe["type"]]
    style = recipe.get("style") or choose(kind["any"]["style"], seed, ".style")
    asked = merge({"seed": seed, "style": style, "name": recipe["type"]}, recipe)
    full = choose(merge(merge(kind["any"], kind.get(style, {})), asked), seed)
    if "floors" not in recipe.get("verandah", {}):
        full["verandah"]["floors"] = min(full["verandah"]["floors"], full["height"]["floors"])
    if "floors" not in recipe.get("portico", {}):
        full["portico"]["floors"] = min(full["portico"]["floors"], full["height"]["floors"])
    check(full)
    return full

# The kit

Windows, doors, columns, ornaments and mouldings. Each is modelled twice: `high`, with every slat, and `low`, a few flat faces. Blender bakes the detail of the first into the textures of the second. Most are in `kit/parts.py`. The grand Victorian ones are in `kit/grand.py`, with pictures of their own.

| | Parts |
|---|---|
| Windows | `window-sash` `window-louvre` `window-arch` `window-dutch` `window-barred` `window-venetian` `window-iron` `window-moorish` `dormer` `fan` |
| Doors, shops | `door-dutch` `door-arch` `door-plain` `shop-open` `shop-planks` `door-goods` |
| Columns | `column-stout` `column-square` `column-tuscan` `column-ionic` `column-post` `column-iron` |
| Ornaments | `urn` `ball` `scroll` `oculus` `hatch` `clock` `cupola` `vent` `lamp` `relief` `finial` |
| Mouldings | `cornice` `cornice-plain` `string` `base` `rail` `coping` `archivolt` `band` `quoin` `balustrade` `railing-iron` `railing-timber` `valance` `eaves` `beam` `fascia` `ridge` `sign` |

To see them all, run `python3 ../viewer/serve.py` and open <http://localhost:8770/gallery.html>. It shows each one as the game gets it: near and far, as bare shape, with its triangles, or as normal map.

## Add a part

1. Look at [the reference pictures](../../library/references/README.md) for that element.
2. In `kit/parts.py`, copy the class nearest to it. Front is -y, x = 0 is the middle, z = 0 the bottom, in metres.
   - `high`: materials are real ones (`paint`, `teak`, `glass`, `iron`, `white` …).
   - `model`, instead of `high`: a [free model](../../library/models/README.md), with its `id` and `scale`. See `Lamp`.
   - `low`: materials are colour slots a building fills in: `joinery`, `trim`, `walls`, `roof`, or `plain` to keep the baked colour. Keep it close to the surface of `high`: within 10 cm in front of it, 40 cm behind.
   - `card`: flat rectangles for the far model.
   - `opening`, `width`, `sill`, `top`: the hole in the wall, and the space the part needs around it.
3. Bake:

   ```sh
   /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 --python kit/bake.py
   ```

   About 25 seconds. `-- --grand` bakes `kit/grand.py` instead; `-- --quick` is rougher; `-- --quick --look` also draws all detailed parts to `kit/look.png`.
4. Look at it in the gallery.
5. Add its name to the right list in `recipe.schema.json`, and to `types.json` if types should use it. Run `python3 generate.py docs` and the tests.

Mouldings are in `kit/trims.py`. Each is a strip 4 m long that repeats, so distances inside it must divide 4.

## What baking writes

- `viewer/library/kit.json`: the low shapes and where they are in the pictures.
- `viewer/library/kit_*` (2048 × 2048): all parts, about 110 pixels to the metre.
- `viewer/library/grand_*`: the parts of `kit/grand.py`.
- `viewer/library/trim_*` (1024 × 2048): all mouldings.

If the kit picture gets full, give large parts a lower `detail` in their `@part(...)` line.
Baking needs `library/textures/ready/`; run `python3 library/textures/prepare.py` once to fetch it.

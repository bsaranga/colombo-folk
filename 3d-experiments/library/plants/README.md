# Plants

Ten plants for the city, each light enough to draw thousands.

| Plant | From |
|---|---|
| Coconut palm, banana | built by `model.py` |
| Rain tree, mango, slender tree, bush, shrub, fern, broad-leaf, tall grass | [Poly Haven](https://polyhaven.com), CC0: free for any use, no credit needed |

They stand in for the real species: the rain tree is a jacaranda, for example.

```sh
python3 make.py            # fetches what is missing (370 MB), then works for about a minute. Needs Blender
```

Blender is expected in `/Applications`. Set `BLENDER` if it is somewhere else.

A downloaded tree has up to 1.8 million triangles. `model.py` turns it into:

- **A near version** of 400 to 600 triangles: a simplified trunk, and flat cards that each show a real clump of its
  leaves. Small plants are four cards, 8 triangles.
- **Far pictures** of the whole plant from 40 directions, for a single card that always faces the viewer. Ferns and grass
  have none: they are not drawn far away.

Results, in `viewer/library/`: `plants.glb`, `plants_near.webp`, `plants_far.webp`, `plants_far_normal.webp` and `plants.json`.

## Change one

In `plants.json`:

| Setting | Effect |
|---|---|
| `scale` | makes the download this many times as large |
| `tint` | red, green and blue of its leaves, times this |
| `clumps`, `trunk` | number of leaf clumps, and triangles of the trunk |
| `pixels` | pixels to the metre on the near pictures |
| `objects` | which parts of the download, and where: name, east, north, turn |

The order of the plants is that of `PLANTS` in `scripts/terrain.py`, which decides where they grow.

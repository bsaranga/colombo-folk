# Textures

Materials for buildings, and eight kinds of ground, made from free textures by [ambientCG](https://ambientcg.com) and [Poly Haven](https://polyhaven.com). All are CC0: free for any use, no credit needed.

`textures.json` lists them: where each comes from, its real size in metres, and what it is for.

```sh
python3 prepare.py              # fetch and convert what is missing
python3 prepare.py brick        # do one again after changing its settings
```

It writes `viewer/library/` for the browser (512 px, in git) and `ready/` for baking (1024 px, not in git).

Each material has three pictures, for physically based rendering (PBR):

| Picture | Holds |
|---|---|
| `_base.webp` | colour, without light or shadow |
| `_normal.avif` | relief: which way each point faces (OpenGL style, green is up). AVIF, because WebP blurs it |
| `_orm.webp` | red: occlusion, green: roughness, blue: metal (always 0 here) |

If the source has no occlusion, it is worked out from the height map.

## The ground

Entries with a `ground` number lie on top of each other in two pictures, `ground_base.webp` (colour) and
`ground_relief.avif` (red and green: the normal, blue: height). The [city](../../../docs/terrain.md) blends them, and uses the
height to let earth fill the joints between cobbles first. `track` is drawn by `prepare.py`.

## Add one

1. Find it on either site and note its id: `ambientcg:Plaster002`, `polyhaven:red_brick`.
2. Add a line to `textures.json`:

   | Setting | Effect |
   |---|---|
   | `from`, `size` | the id, and how many metres the picture covers |
   | `neutral` | grey of this brightness, so that a building can tint it |
   | `tint` | shifts the average to this colour and keeps the variation |
   | `soften` | less contrast between tiles, 0 to 1 |
   | `even` | removes large blotches, which show the repeat, 0 to 1 |
   | `relief` | makes the normal map this many times steeper |
   | `deep` | adds the larger unevenness from the height map: metres from its lowest to its highest point |
   | `rough` | stretches the roughness to this range: 0 is a mirror, 1 is chalk |
   | `joints` | cuts joints: blocks across, courses, width in metres, shift of every second course (0.5 for brickwork, 0 for tiles) |
   | `alpha` | see-through, for stains |
   | `fallen` | ragged holes in plaster with this material inside |
   | `banded` | bands of white plaster across brick: their share of the height |
   | `baked` | only used inside the kit pictures, so no copy for the browser |

3. Run `prepare.py`, and look at it in the [gallery](../../README.md#try-it). Move the light to judge the relief, and view each map by itself.

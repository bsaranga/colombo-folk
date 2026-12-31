# Textures

14 materials made from 12 free textures by [ambientCG](https://ambientcg.com) and [Poly Haven](https://polyhaven.com). All are CC0: free for any use, no credit needed.

`textures.json` lists them: where each comes from, its real size in metres, and what it is for.

```sh
python3 prepare.py              # fetch and convert what is missing
python3 prepare.py brick        # do one again after changing its settings
```

It writes `viewer/library/` for the browser (512 px, in git) and `ready/` for baking (1024 px, not in git).

## Add one

1. Find it on either site and note its id: `ambientcg:Plaster002`, `polyhaven:red_brick`.
2. Add a line to `textures.json`:

   | Setting | Effect |
   |---|---|
   | `from`, `size` | the id, and how many metres the picture covers |
   | `neutral` | grey of this brightness, so that a building can tint it |
   | `tint` | shifts the average to this colour and keeps the variation |
   | `soften` | less contrast between tiles, 0 to 1 |
   | `joints` | cuts block joints: across, courses, width in metres |
   | `alpha` | see-through, for stains |
   | `fallen` | ragged holes in plaster with this material inside |
   | `baked` | only used inside the kit pictures, so no copy for the browser |

3. Run `prepare.py`. Unless it is `baked`, add the name to `viewer/library/materials.json`.

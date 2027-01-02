# Buildings modelled in Blender

From a design sheet to a detailed model, one script for each building. The originals are for close views and pictures. The game gets [light versions](#for-the-game) of them.

![The Harbour Office](harbour-office.webp)

**The Harbour Office** belongs to the Port District.

| File | What it is |
|---|---|
| `harbour-office.blend` | The model, ready to open. Press 0 on the number pad for the view on the sheet |
| `harbour_office.py` | Builds it, in eight stages |
| `shaping.py` | The shapes that buildings share: walls with arches, mouldings, balusters, shutters, round tiles |
| `weathering.py` | Rain that ages a building |
| `ropes.py` | Ropes that fall and settle |
| `flags.py` | Flags that wave without a seam |
| `flag.npz` | The movement of the flag: 96 frames |
| `harbour_office_game.py` | Makes the light versions for the game |
| `light.py` | What light versions share: simple shapes, baking, compressed pictures, the `.glb` file |
| `test_game_models.py` | Checks the files for the game |
| `weather/` | What the rain left behind: four pictures and the traces of about 1,500 drops |

The textures are not in git. If surfaces are pink, run `python3 prepare.py` in [library/textures/](../library/textures/README.md).

## Change it

Sizes are at the top of `harbour_office.py`. Then build it again, which replaces the file:

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python harbour_office.py -- harbour-office.blend
```

The shutters at the back are random: shut, ajar, open or gone, with slats missing. For another arrangement, change the number in `random.Random(13)` in `joinery()`. How far they open and how worn they are is in `shutters()` in `shaping.py`.

Changes made by hand in the `.blend` are lost when you do this. Save those under another name.

## For the game

Three versions, in `../viewer/models/`. Each is one file with everything in it: the building, the weathering baked into its pictures, and the flag.

| File | From | Triangles | Pictures | Size |
|---|---|---|---|---|
| `harbour-office-near.glb` | 0 m | 3,471 | 1024 pixels | 1.4 MB |
| `harbour-office-mid.glb` | 700 m | 1,597 | 512 pixels | 460 KB |
| `harbour-office-far.glb` | 1400 m | 373 | 256 pixels | 50 KB |

The original has 278,384 triangles. The city's camera comes no closer than 500 m, where a metre is about 6 pixels. So balusters, slats and tiles are only painted on.

In the city it stands on the plots that `data/placed.json` names ([how](../../docs/density.md#a-model-on-several-plots)). Run `scripts/generate-city.py` after making the files again: it copies them.

See them in the [viewer](../README.md#try-it): choose `harbour-office`. The view `city` is the closest that the city gets.

Make them again after changing the original (about 5 minutes), then run the test:

```sh
brew install basis_universal          # once: compresses the pictures
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 --python harbour_office_game.py
python3 test_game_models.py
```

Good to know when loading them:

- **Pictures** are KTX2, which stays compressed on the graphics card. three.js needs its `KTX2Loader` for that; `web/wwwroot/js/city/copies.js` shows how.
- **The flag** is an animation called `wave`, 4 seconds long, without a seam. It is a mix of 5 to 16 shapes, so it costs almost nothing.
- **The middle of the quay** is the middle of the model, its paving is at height 0, and the front looks south, as with the landmarks. The quay goes 1.05 m down.
- **Shadows:** set `shadowSide` to `DoubleSide`, as for everything in the city. Faces that nobody sees are left out.
- **Sharpness:** set `anisotropy` to 8 on the pictures, as for everything in the city. Without it the far version looks washed out.

## The rope on the anchor

It is drawn as a line in the air, in `anchor_rope()` in `harbour_office.py`. Each time you build, a simulation lets it fall: it has weight, stiffness and friction, and lands on the paving, the anchor, the crates and itself. This takes about 15 seconds. The result is a spline, so you can still move its points by hand in Blender.

- **Thicker, or more loops in the coil:** change `thick` (half the width, in metres) and `loops`.
- **Another route:** change the points in `fall`, `coil` and `end`.
- **Stiffer or rougher:** change `bend` and `grip` in `settle()` in `ropes.py`.

## The flag

Press Space in Blender to see it wave. It repeats every 96 frames (4 seconds at 24 a second), and nothing has to be simulated to play it.

It was simulated once with Blender's cloth, in a wind whose gusts also repeat every 96 frames. The stretch whose ends are most alike was cut out, and its ends blended. To change the wind or the cloth, edit the values in `fly()` in `flags.py`, run this (about 10 seconds), and build as above:

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python harbour_office.py -- wind
```

To turn the flag, rotate the object "Flag".

## Weathering

![Where the water runs](water-trails.webp)

1.5 million drops fall on the model in three winds. Each runs down the surface, takes up dust and rust, leaves some of it on the way, clings to edges, drips and splashes. Water fills the joints between stones and runs on, so the pattern goes across the whole surface. Level ground has shallow hollows, where it collects (`sunk()` in `harbour_office.py`). What they leave is painted into pictures, which the materials lay over the textures:

| Colour | Means | Looks like |
|---|---|---|
| Red | Dirt | Dark streaks |
| Green | Damp | Moss, where enough water stays |
| Blue | Rust from iron | Brown streaks |

- **More or less of it:** in Blender, open any material, go into the group "Weathering" and change "Amount". It works for all materials at once.
- **See the water:** show the collection "9 Water trails (hidden)".
- **After changing the building's shape:** the pictures no longer fit, and the weathering stays off until it has rained again (a few minutes). Then build as above.

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python harbour_office.py -- rain
```

The winds and the strength of each colour are in `harbour_office.py`: `rain()` and `STRENGTH`.

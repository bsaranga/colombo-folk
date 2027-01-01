# Free models

Street things, made from free (CC0) models found on [Horrd](https://horrd.com/developers/). The originals have up to 171,000 triangles, more than a phone should draw for a potted palm. `bake.py` makes three light versions of each and bakes the detail into one shared set of pictures.

![A shop with street things around it](street.webp)

| Version | Used from | Triangles |
|---|---|---|
| `near` | 0 | 500 to 4,200 |
| `mid` | 9 times its own size | a third to a half |
| `far` | 50 times its size, about 30 pixels high | 2 to 180: a plain outline, or flat cut-outs |
| nothing | 130 times its size | |

So a cart changes later than a jar. The distances are in `viewer/props.js`.

## What there is

| Name | | By |
|---|---|---|
| `lamp-post` | Cast-iron gas lamp on a post. | [Josh Dean](https://polyhaven.com/a/street_lamp_01) |
| `bench` | Garden bench: teak slats on cast-iron ends. | [Universal Home project, created with OpenAI Codex](https://horrd.com/asset/universal-home-904-collection36-cc0) |
| `gate` | Wrought-iron garden gate with a length of railing. | [Horrd Universal City project, created with GPT-6.3 Astra](https://horrd.com/asset/universal-city-h215-garden-gate-cc0) |
| `fountain` | Tiered stone fountain for a courtyard. | [The Base Mesh](https://www.thebasemesh.com/asset/tiered-fountain-01) |
| `cannon` | Ship's gun on a wooden carriage, for a fort or a quay. | [Yann Kervran, James Ray Cock](https://polyhaven.com/a/cannon_01) |
| `cart` | Wooden cart with four spoked wheels. | [Riley Brown](https://rileyb3d.com/library/woodcart) |
| `cask` | Wooden cask with iron hoops, for arrack or coconut oil. | [Riley Brown](https://rileyb3d.com/library/woodbarrel) |
| `crate` | Slatted wooden crate. | [The Base Mesh](https://www.thebasemesh.com/asset/wooden-produce-crate) |
| `chest` | Merchant's wooden chest. | [James Ray Cock](https://polyhaven.com/a/wooden_crate_01) |
| `sacks` | Two burlap sacks, tied at the neck. | [Riley Brown](https://rileyb3d.com/library/burlapsack) |
| `rope` | Coil of heavy rope. | [Riley Brown](https://rileyb3d.com/library/rope) |
| `basket` | Woven basket with its lid beside it. | [Kuutti Siitonen](https://polyhaven.com/a/wicker_basket_02) |
| `jar` | Earthenware water jar. | [The Cleveland Museum of Art](https://www.clevelandart.org/art/1995.210) |
| `banana` | Banana plant in a stoneware pot. | [Universal Home project, created with OpenAI Codex](https://horrd.com/asset/universal-home-959-collection38-cc0) |
| `palm` | Areca palm in a woven pot. | [Universal Home project, created with OpenAI Codex](https://horrd.com/asset/universal-home-167-plants-cc0) |
| `shop-sign` | Hanging sign on an iron bracket, without letters. | [Horrd Universal City project, created with GPT-6.3 Astra](https://horrd.com/asset/universal-city-h173-projecting-shop-sign-cc0) |

The kit's wall lantern is also from there (Universal Home project, created with OpenAI Codex; `Lamp` in `generator/kit/parts.py`).

## Add one

1. Find a model: <https://horrd.com/assets/>, or `https://horrd.com/v1/assets?kind=Model&q=barrel`. The `id` is what you need. Only CC0 is accepted, and there are 100 downloads a day.
2. Add it to `models.json`:

   | Setting | |
   |---|---|
   | `id`, `about` | which model, and what it is |
   | `triangles` | for the near version |
   | `afar` | the far version. `solid`: an outline, for compact things. `melt`: simplified further. `plant`, `fence`: flat cut-outs for those. Without it: three crossed cut-outs |
   | `mid` | share of the triangles for the middle version, if not 0.36 |
   | `shell` | materials that only need an outline, such as wickerwork. `[""]` is all of them |
   | `detail` | more or fewer pixels than usual, 1 is normal |
   | `turn` | degrees, if its front does not face you |

3. Run it, about a minute:

   ```sh
   /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 --python bake.py
   ```

   It prints the triangles of each version, and how many pixels each has to the metre. `-- --quick` is rougher.
4. Look at all three versions in the [gallery](../../README.md#try-it).

It writes `viewer/library/props.glb` and `props_base`, `props_normal`, `props_orm`.

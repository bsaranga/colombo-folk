# Building generator

A recipe describes one building. The generator fills in what the recipe leaves open, using the seed, and writes two models: `near`, and `far` for 90 m and beyond.

![Five outlines, one and two floors, two seeds](docs/examples.webp)

## Make a building

**1. Get an outline** from a map or a drawing ([all the ways](docs/layouts.md)):

```sh
python3 generate.py outline osm w1552350257 --name my-shop --save recipes
```

**2. Edit the recipe.** Only `schemaVersion`, `type` and `plan` are required:

```json
{
  "schemaVersion": 1,
  "type": "shophouse",
  "style": "dutch",
  "seed": 7,
  "plan": {"outline": [[0, 0], [8, 0], [8, 20], [0, 20]], "front": 0, "shared": [1, 3]},
  "height": {"floors": 2},
  "gable": "scrolled",
  "condition": "worn"
}
```

All settings: [docs/parameters.md](docs/parameters.md).

**3. Build and look.**

```sh
python3 generate.py check recipes/my-shop.json
python3 generate.py build recipes/my-shop.json
python3 generate.py build recipes/my-shop.json --seeds 1-8 --floors 1-3     # compare variations
```

Models go to `viewer/models/generated/`; `--out` changes that, `--clean` removes earlier ones. When you have found a seed you like, write it into the recipe.

## What comes out

- `<name>-near.glb`, `<name>-far.glb`: metres, y up, entrance facing +Z, origin at street level in the middle of the plot.
- `index.json`: size, triangle counts, place and the complete recipe of every building.
- In each file, `nodes[0].extras`: the same facts, and the footprint.

| | near | far |
|---|---|---|
| shophouse, bungalow | 600 to 5,000 triangles | 200 to 800 |
| civic | 4,500 to 12,500 | 800 to 2,500 |
| any, per metre of wall on each floor | under 36 | under 7 |

A third level, `Building(recipe, "mass")`, has only bare walls and a roof: about 20 to 300 triangles. The city draws
buildings far away with it. `generate.py` does not write it.

## Use in the game

The files hold no pictures, only material names. All buildings share the textures in `viewer/library/`, so a second building costs geometry only. `loadBuilding()` in [viewer/scene.js](../viewer/scene.js) does the following:

- look up `<name>_base.webp`, `_normal.avif` and `_orm.webp` (red: occlusion, green: roughness, blue: metal)
- `vertexColors: true`; they carry the building's colours
- `flipY = false` on textures and `normalScale.y = -1`
- light the scene with `sky.hdr` as well as a sun: without it, polished floors and glass have nothing to reflect
- `trim-open` uses the `trim` pictures with `alphaTest: 0.5`, double sided
- `stain-*` and `plaster-fallen` are transparent and cast no shadow

To put a building in its place: position from `lat`, `lon`, then `rotation.y = 180° - bearing` ([viewer/block.js](../viewer/block.js)).

## Change it

| To change | Edit |
|---|---|
| what a type or style usually looks like | `types.json` |
| which settings exist | `recipe.schema.json`, then `python3 generate.py docs` |
| how they become walls and roofs | `building.py` |
| windows, doors, columns, mouldings | `kit/` ([how](docs/kit.md)) |
| import from maps and drawings | `layouts.py` |

`python3 -m unittest` checks all of it in about 15 seconds. New settings must be optional, so that old recipes keep working.

## Not there yet

- Development stages; interiors; the types below.
- Broken windows or missing tiles for `derelict`: it only affects walls and paint.
- Curved walls: they become short straight ones.
- `viewer/props.js` places [street things](../library/models/README.md), any number of them in two draw calls, and picks each one's version by distance.
- Every building is 7 to 11 draw calls. Merge a block's buildings by material before showing hundreds on a phone.
- Textures take about 130 MB of graphics memory. Compressing them to KTX2 should cut that to roughly a quarter.

### More types

Suggestions, by what the districts tell about themselves. Each needs parts that do not exist yet.

| Type | District | Missing parts |
|---|---|---|
| Works with a tall chimney | The Foundry Ward | round brick chimney with an iron-banded top, sawtooth roof with glazing, boiler house, kiln, smoke |
| Covered market hall | The Old Bazaar | cast-iron columns and trusses, roof lantern with louvres, open bays, stalls and awnings |
| Places of worship: church, mosque, kovil, temple | all | spire and belfry, minaret and onion dome, gopuram, dagoba; pointed windows, stained glass |
| Wharf and customs house | Port District | quay wall with steps, hand crane, hoist beam, bollards, crates and barrels, clock gable |
| Shipyard and sail loft | Port District | slipway, ribs of a ship under construction, sheer legs, timber stacks |
| Mansion with grounds | Cinnamon Enclave | porte-cochère, bay window, wrought-iron gates, gate lodge, estate wall, palms and hedges |
| Tavern or inn | The Old Bazaar, Port District | hanging sign, street lantern, open gallery on posts, carriage arch, yard with stables |
| Rows of workers' rooms | The Foundry Ward, The Old Bazaar | long low range with one verandah, outside kitchen, well, washing lines |
| School or mission | all | bell cote, tall classroom windows, covered walk, porch with a cross or a crest |
| Railway goods depot, engine shed, water tower | along the rails | loading platform with canopy, track-wide doors, smoke vents, iron tank on a brick base |
| Theatre or assembly rooms | Cinnamon Enclave | glass and iron canopy, statues, oval windows, poster boards |
| Police or fire station | all | lookout tower, wide double doors, bell |

# Parameters

Made from `recipe.schema.json` and `types.json` by `python3 generate.py docs`. Do not edit.

Only `schemaVersion`, `type` and `plan.outline` are required. The last columns show what each type uses if you leave a parameter out; "a / b" and "1 to 2" are chosen by the seed. Styles change some of these: see `types.json`.

## General

| Parameter | Values | Meaning | civic | shophouse | bungalow | warehouse | canopy | grand |
|---|---|---|---|---|---|---|---|---|
| `schemaVersion` | `1` | Version of this format. |  |  |  |  |  |  |
| `name` | text | Used for file names. Default: the recipe's own file name. |  |  |  |  |  |  |
| `type` | `civic`, `shophouse`, `bungalow`, `warehouse`, `grand`, `canopy` | Kind of building. Sets the defaults. A canopy is only a roof on iron columns. |  |  |  |  |  |  |
| `style` | `british`, `dutch`, `mixed` | Colonial style. Also sets mouldings: British walls get string courses and cornices, Dutch walls stay plain. | british / mixed | dutch / mixed / british | british / mixed / dutch | british | british | british |
| `seed` | whole number | Same recipe and seed, same building. Default 1. |  |  |  |  |  |  |
| `condition` | `excellent`, `good`, `worn`, `damaged`, `derelict` | Rain stains, damp, faded paint and fallen plaster. | excellent / good / worn | good / worn / damaged | excellent / good / worn | good / worn / damaged | good | excellent / good / worn |
| `bay` | number, 2 to 8 | Wanted distance between windows, in metres. Adjusted so that whole bays fit each wall. | 3.4 to 4 | 2.9 to 3.2 | 3.2 to 3.8 | 4.2 to 4.7 | 4.2 to 4.7 | 3.8 to 4.3 |
| `door` | `none`, `door-dutch`, `door-arch`, `door-plain` | Main door, in the middle of the entrance wall. | door-arch | none | door-arch | none | none | door-arch |
| `gable` | `none`, `plain`, `scrolled`, `bell`, `stepped` | Shaped gable on the entrance front: the whole end if that is where the ridge ends, else a smaller one in the middle. | none | scrolled / bell / stepped / none | none | plain / stepped / bell | plain / stepped / bell | none |
| `tower` | `none`, `cupola`, `clock` | Open belfry on the roof, or the same on a square clock tower. | none / cupola / clock | none | none | none | none | none / cupola / clock |
| `turrets` | `none`, `dome`, `spire` | Eight-sided turrets on the corners of the street front, from the ground up, under a lead dome or a slate spire. | none | none | none | none | none | dome / spire |
| `lamps` | `true`, `false` | Lanterns beside the main door. | yes | no | yes | no | no | yes |

## plan

The ground the building covers, verandahs and porticoes included.

| Parameter | Values | Meaning | civic | shophouse | bungalow | warehouse | canopy | grand |
|---|---|---|---|---|---|---|---|---|
| `outline` | list of points `[x, y]` | Corners in metres, in either direction, last corner not repeated. Wall n runs from corner n to corner n + 1. |  |  |  |  |  |  |
| `front` | whole number or list of: whole number | Number of the wall with the entrance. On a corner plot a list: the entrance wall first. Default 0. |  |  |  |  |  |  |
| `shared` | list of: whole number | Walls that touch a neighbour. They stay blank. |  |  |  |  |  |  |
| `courts` | list of: list of points `[x, y]` | Open yards inside the outline. |  |  |  |  |  |  |
| `source` | text | Where the outline came from, such as osm:w1164774105. |  |  |  |  |  |  |

## height

Metres.

| Parameter | Values | Meaning | civic | shophouse | bungalow | warehouse | canopy | grand |
|---|---|---|---|---|---|---|---|---|
| `floors` | whole number, 1 to 6 | Number of storeys. | 2 | 2 | 1 | 1 | 1 | 3 / 4 |
| `ground` | number, 2.8 to 7 | Ground floor height. | 4.4 to 4.9 | 3.7 to 4.1 | 3.7 to 4.2 | 5.4 to 6.4 | 4.6 to 5.2 | 5 to 5.5 |
| `floor` | number, 2.8 to 7 | Height of each floor above. | 4.2 to 4.7 | 3.4 to 3.8 | 3.6 | 3.8 | 3.8 | 4.1 to 4.5 |
| `plinth` | number, 0 to 2 | Ground floor level above the street. | 0.7 to 1.1 | 0.2 | 0.5 to 0.8 | 0.3 | 0 | 0.4 to 0.8 |
| `walls` | number, 2.8 to 30 | Street to top of wall. If given, the floors are stretched to fit. |  |  |  |  |  |  |

## walls

| Parameter | Values | Meaning | civic | shophouse | bungalow | warehouse | canopy | grand |
|---|---|---|---|---|---|---|---|---|
| `finish` | `limewash`, `brick`, `banded`, `stone` | Surface of all walls. Banded: brick with bands of white plaster. Stone: dressed blocks, tinted by colours.walls. | limewash / brick | limewash | limewash | brick / limewash | brick / limewash | limewash / brick / banded / stone |
| `ground` | `same`, `jointed` | Ground floor: same as above, or stucco lined out as stone blocks. | jointed / same | same | same | same | same | jointed |
| `corners` | `none`, `quoins`, `pilasters` | Corner blocks, or flat piers between the bays of the front. | quoins / pilasters | none | none | pilasters | pilasters | quoins / pilasters |

## colours

Hex colours, lower case.

| Parameter | Values | Meaning | civic | shophouse | bungalow | warehouse | canopy | grand |
|---|---|---|---|---|---|---|---|---|
| `walls` | `#rrggbb` | Limewash. | #f3ede0 / #efe3c4 / #e8d3a2 / #e4c4a0 / #f4f1ea | #f2ead8 / #ecd9ae / #dcb98a / #e7c3b0 / #c9d5cc / #b9cbd6 | #f4efe2 / #efe0bb / #e6cfae | #e9dcbd / #dcc9a0 / #d9d6c8 | #e9dcbd / #dcc9a0 / #d9d6c8 | #f3ede0 / #efe3c4 / #e6c48f / #b5453a / #e4dccb |
| `trim` | `#rrggbb` | Mouldings, columns, window surrounds. | #f7f4ec | #f6f2e8 | #f7f4ec | #efe8d8 | #efe8d8 | #f7f4ec |
| `joinery` | `#rrggbb` | Shutters, doors, timber railings, shop boards. | #2f5a4a / #33506b / #5b3a26 / #e9e4d6 | #2f5a4a / #7a2f25 / #33506b / #5b3a26 / #8a6a2c | #2f5a4a / #e9e4d6 / #5b3a26 | #2f5a4a / #7a2f25 / #4a4f52 / #33506b | #2f5a4a / #7a2f25 | #2f5a4a / #33506b / #5b3a26 / #e9e4d6 |
| `roof` | `#rrggbb` | Multiplies the tile picture; #ffffff leaves it as it is. | #ffffff / #d8c8ba / #b9a898 | #ffffff / #e2cbb8 / #c4b2a0 / #a79a8c | #ffffff / #dccbbb / #b9a898 | #b8b4ac / #a8786a / #8d9a92 / #c9a58c | #b8b4ac | #ffffff / #e6e9ee / #cfc8c4 |

## windows

| Parameter | Values | Meaning | civic | shophouse | bungalow | warehouse | canopy | grand |
|---|---|---|---|---|---|---|---|---|
| `ground` | `none`, `window-sash`, `window-louvre`, `window-arch`, `window-dutch`, `window-barred`, `window-venetian`, `window-iron`, `window-moorish` | Ground floor, street fronts. | window-arch | window-dutch | window-sash | window-iron | window-iron | window-arch |
| `best` | `none`, `window-sash`, `window-louvre`, `window-arch`, `window-dutch`, `window-barred`, `window-venetian`, `window-iron`, `window-moorish` | First floor of street fronts, if it should be finer than the floors above. | window-sash | window-dutch / window-louvre | window-sash | window-arch | window-arch | window-venetian |
| `upper` | `none`, `window-sash`, `window-louvre`, `window-arch`, `window-dutch`, `window-barred`, `window-venetian`, `window-iron`, `window-moorish` | Upper floors, street fronts. | window-sash | window-dutch / window-louvre | window-sash | window-arch | window-arch | window-sash / window-arch |
| `verandah` | `none`, `window-sash`, `window-louvre`, `window-arch`, `window-dutch`, `window-barred`, `window-venetian`, `window-iron`, `window-moorish` | Walls behind a verandah. | window-louvre | window-louvre | window-louvre | window-louvre | window-louvre | window-louvre |
| `side` | `none`, `window-sash`, `window-louvre`, `window-arch`, `window-dutch`, `window-barred`, `window-venetian`, `window-iron`, `window-moorish` | Sides and back. High small windows if the part is window-barred. | window-sash | window-barred | window-sash | window-iron | window-iron | window-sash |

## shops

| Parameter | Values | Meaning | civic | shophouse | bungalow | warehouse | canopy | grand |
|---|---|---|---|---|---|---|---|---|
| `front` | `true`, `false` | Shops along the ground floor of street fronts. | no | yes | no | yes | yes | no |
| `goods` | `true`, `false` | Wide loading doors in every second bay instead of shops, front and back. | no | no | no | yes | yes | no |
| `open` | number, 0 to 1 | Share of shops that are open; the others are boarded up for the day. | 0.8 | 0.5 to 1 | 0 | 0.5 | 0.5 | 0.9 |
| `signs` | `true`, `false` | Painted boards above the shops. | no | yes / no | no | no | no | no |

## verandah

| Parameter | Values | Meaning | civic | shophouse | bungalow | warehouse | canopy | grand |
|---|---|---|---|---|---|---|---|---|
| `kind` | `none`, `columns`, `arcade` | Open, on columns, or behind an arcade of round arches. | arcade / none | columns / arcade / none | columns | none | none | arcade / none |
| `sides` | list of: `front`, `side`, `rear`, `court` | Which walls have one. | front | front | front / front+side | front | front | front |
| `depth` | number, 1.2 to 5 | Metres, taken out of the outline. Narrower, or left out, where the plan is too tight. | 2.4 to 3 | 1.9 to 2.4 | 2.4 to 3 | 2.2 | 2.2 | 2.8 to 3.4 |
| `floors` | whole number, 1 to 5 | How many storeys have it. | 1 / 2 | 1 | 1 | 1 | 1 | 1 |
| `above` | `lean-to`, `rooms` | What is on top if the building is higher: its own roof, or rooms built out over it. Ignored if it reaches the top: the main roof covers it. | rooms | lean-to / rooms | lean-to | lean-to | lean-to | rooms |
| `tall` | `true`, `false` | Columns run the whole height with no floors between, as at the Dutch Museum. | no | no | no | no | no | no |
| `column` | `column-stout`, `column-square`, `column-tuscan`, `column-ionic`, `column-post` | Kind of column. Upper floors of an arcade use it too. | column-tuscan | column-stout / column-square | column-post / column-tuscan | column-post | column-post | column-tuscan |
| `railing` | `none`, `railing-iron`, `railing-timber`, `balustrade` | Between the columns of upper floors. | balustrade | railing-timber / railing-iron | railing-timber | none | none | balustrade |
| `valance` | `true`, `false` | Fretwork boards hanging between the columns, under the eaves. | no | no | yes | no | no | no |

## portico

| Parameter | Values | Meaning | civic | shophouse | bungalow | warehouse | canopy | grand |
|---|---|---|---|---|---|---|---|---|
| `columns` | `0`, `2`, `4`, `6`, `8` | Number of columns; 0 for no portico. | 4 / 6 | 0 | 0 / 2 | 0 | 0 | 0 |
| `column` | `column-tuscan`, `column-ionic`, `column-square`, `column-post` | Kind of column. | column-ionic / column-tuscan | column-tuscan | column-square | column-tuscan | column-tuscan | column-ionic |
| `floors` | whole number, 1 to 5 | Storeys that the columns span. | 2 | 1 | 1 | 1 | 1 | 2 |
| `depth` | number, 1.5 to 6 | Metres, taken out of the outline. Left out where the plan is too tight. | 2.8 to 3.4 | 2.4 | 2.6 | 2.4 | 2.4 | 3.2 |

## roof

| Parameter | Values | Meaning | civic | shophouse | bungalow | warehouse | canopy | grand |
|---|---|---|---|---|---|---|---|---|
| `shape` | `hip`, `gable`, `parapet`, `mansard` | Sloping on all sides, upright at the narrow ends, low behind a parapet, or a steep storey with dormers and a flat top. | hip / parapet | gable / hip | hip | gable | gable | mansard |
| `pitch` | number, 15 to 50 | Degrees. Lowered on deep buildings so that the roof stays below 7.5 m. | 26 to 31 | 34 to 40 | 28 to 34 | 27 to 33 | 24 | 30 |
| `tiles` | `round`, `flat`, `slate`, `iron` | Half-round clay (Dutch period), interlocking clay (British period), Welsh slate, or corrugated iron. | flat / slate | round | flat | iron / flat | iron | slate |
| `overhang` | number, 0 to 1.2 | Eaves beyond the wall, in metres. | 0.5 | 0.45 | 0.6 | 0.35 | 0.35 | 0.4 |
| `vents` | whole number, 0 to 5 | Louvred ventilators on the ridge. | 0 / 2 | 0 | 0 / 1 | 0 | 0 | 0 |
| `lantern` | `true`, `false` | A raised strip along the ridge that lets heat and smoke out, as on sheds. | no | no | no | yes | yes | no |

## parapet

Only with roof.shape parapet.

| Parameter | Values | Meaning | civic | shophouse | bungalow | warehouse | canopy | grand |
|---|---|---|---|---|---|---|---|---|
| `kind` | `balustrade`, `solid` | Turned balusters, or a wall. | balustrade | solid | solid | solid | solid | balustrade |
| `urns` | `true`, `false` | Urns on the piers of the entrance front. | yes / no | no | no | no | no | yes |
| `panel` | `true`, `false` | Raised panel with a wreath above the entrance. | no | yes | no | no | no | no |

## place

Where it stands. Copied into the model's metadata; the model itself always faces +Z with its origin in the middle of the plot.

| Parameter | Values | Meaning | civic | shophouse | bungalow | warehouse | canopy | grand |
|---|---|---|---|---|---|---|---|---|
| `lat` | number, -90 to 90 | WGS84, middle of the plot. |  |  |  |  |  |  |
| `lon` | number, -180 to 180 | WGS84, middle of the plot. |  |  |  |  |  |  |
| `bearing` | number, 0 to 360 | Compass direction the entrance faces, in degrees. |  |  |  |  |  |  |

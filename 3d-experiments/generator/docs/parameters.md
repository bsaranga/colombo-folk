# Parameters

Made from `recipe.schema.json` and `types.json` by `python3 generate.py docs`. Do not edit.

Only `schemaVersion`, `type` and `plan.outline` are required. The last three columns show what each type uses if you leave a parameter out; "a / b" and "1 to 2" are chosen by the seed. Styles change some of these: see `types.json`.

## General

| Parameter | Values | Meaning | civic | shophouse | bungalow |
|---|---|---|---|---|---|
| `schemaVersion` | `1` | Version of this format. |  |  |  |
| `name` | text | Used for file names. Default: the recipe's own file name. |  |  |  |
| `type` | `civic`, `shophouse`, `bungalow` | Kind of building. Sets the defaults. |  |  |  |
| `style` | `british`, `dutch`, `mixed` | Colonial style. Also sets mouldings: British walls get string courses and cornices, Dutch walls stay plain. | british / mixed | dutch / mixed / british | british / mixed / dutch |
| `seed` | whole number | Same recipe and seed, same building. Default 1. |  |  |  |
| `condition` | `excellent`, `good`, `worn`, `damaged`, `derelict` | Rain stains, damp, faded paint and fallen plaster. | excellent / good / worn | good / worn / damaged | excellent / good / worn |
| `bay` | number, 2 to 8 | Wanted distance between windows, in metres. Adjusted so that whole bays fit each wall. | 3.4 to 4 | 2.9 to 3.2 | 3.2 to 3.8 |
| `door` | `none`, `door-dutch`, `door-arch`, `door-plain` | Main door, in the middle of the entrance wall. | door-arch | none | door-arch |
| `gable` | `none`, `plain`, `scrolled`, `bell`, `stepped` | Shaped gable on the entrance front: the whole end if that is where the ridge ends, else a smaller one in the middle. | none | scrolled / bell / stepped / none | none |
| `tower` | `none`, `cupola`, `clock` | Open belfry on the roof, or the same on a square clock tower. | none / cupola / clock | none | none |
| `lamps` | `true`, `false` | Lanterns beside the main door. | yes | no | yes |

## plan

The ground the building covers, verandahs and porticoes included.

| Parameter | Values | Meaning | civic | shophouse | bungalow |
|---|---|---|---|---|---|
| `outline` | list of points `[x, y]` | Corners in metres, in either direction, last corner not repeated. Wall n runs from corner n to corner n + 1. |  |  |  |
| `front` | whole number or list of: whole number | Number of the wall with the entrance. On a corner plot a list: the entrance wall first. Default 0. |  |  |  |
| `shared` | list of: whole number | Walls that touch a neighbour. They stay blank. |  |  |  |
| `courts` | list of: list of points `[x, y]` | Open yards inside the outline. |  |  |  |
| `source` | text | Where the outline came from, such as osm:w1164774105. |  |  |  |

## height

Metres.

| Parameter | Values | Meaning | civic | shophouse | bungalow |
|---|---|---|---|---|---|
| `floors` | whole number, 1 to 5 | Number of storeys. | 2 | 2 | 1 |
| `ground` | number, 2.8 to 7 | Ground floor height. | 4.4 to 4.9 | 3.7 to 4.1 | 3.7 to 4.2 |
| `floor` | number, 2.8 to 7 | Height of each floor above. | 4.2 to 4.7 | 3.4 to 3.8 | 3.6 |
| `plinth` | number, 0 to 2 | Ground floor level above the street. | 0.7 to 1.1 | 0.2 | 0.5 to 0.8 |
| `walls` | number, 2.8 to 30 | Street to top of wall. If given, the floors are stretched to fit. |  |  |  |

## walls

| Parameter | Values | Meaning | civic | shophouse | bungalow |
|---|---|---|---|---|---|
| `finish` | `limewash`, `brick` | Surface of all walls. | limewash | limewash | limewash |
| `ground` | `same`, `jointed` | Ground floor: same as above, or stucco lined out as stone blocks. | jointed / same | same | same |
| `corners` | `none`, `quoins`, `pilasters` | Corner blocks, or flat piers between the bays of the front. | quoins / pilasters | none | none |

## colours

Hex colours, lower case.

| Parameter | Values | Meaning | civic | shophouse | bungalow |
|---|---|---|---|---|---|
| `walls` | `#rrggbb` | Limewash. | #f3ede0 / #efe3c4 / #e8d3a2 / #e4c4a0 / #f4f1ea | #f2ead8 / #ecd9ae / #dcb98a / #e7c3b0 / #c9d5cc / #b9cbd6 | #f4efe2 / #efe0bb / #e6cfae |
| `trim` | `#rrggbb` | Mouldings, columns, window surrounds. | #f7f4ec | #f6f2e8 | #f7f4ec |
| `joinery` | `#rrggbb` | Shutters, doors, timber railings, shop boards. | #2f5a4a / #33506b / #5b3a26 / #e9e4d6 | #2f5a4a / #7a2f25 / #33506b / #5b3a26 / #8a6a2c | #2f5a4a / #e9e4d6 / #5b3a26 |
| `roof` | `#rrggbb` | Multiplies the tile picture; #ffffff leaves it as it is. | #ffffff | #ffffff | #ffffff |

## windows

| Parameter | Values | Meaning | civic | shophouse | bungalow |
|---|---|---|---|---|---|
| `ground` | `none`, `window-sash`, `window-louvre`, `window-arch`, `window-dutch`, `window-barred` | Ground floor, street fronts. | window-arch | window-dutch | window-sash |
| `upper` | `none`, `window-sash`, `window-louvre`, `window-arch`, `window-dutch`, `window-barred` | Upper floors, street fronts. | window-sash | window-dutch / window-louvre | window-sash |
| `verandah` | `none`, `window-sash`, `window-louvre`, `window-arch`, `window-dutch`, `window-barred` | Walls behind a verandah. | window-louvre | window-louvre | window-louvre |
| `side` | `none`, `window-sash`, `window-louvre`, `window-arch`, `window-dutch`, `window-barred` | Sides and back. High small windows if the part is window-barred. | window-sash | window-barred | window-sash |

## shops

| Parameter | Values | Meaning | civic | shophouse | bungalow |
|---|---|---|---|---|---|
| `front` | `true`, `false` | Shops along the ground floor of street fronts. | no | yes | no |
| `open` | number, 0 to 1 | Share of shops that are open; the others are boarded up for the day. | 0.8 | 0.5 to 1 | 0 |
| `signs` | `true`, `false` | Painted boards above the shops. | no | yes / no | no |

## verandah

| Parameter | Values | Meaning | civic | shophouse | bungalow |
|---|---|---|---|---|---|
| `kind` | `none`, `columns`, `arcade` | Open, on columns, or behind an arcade of round arches. | arcade / none | columns / arcade / none | columns |
| `sides` | list of: `front`, `side`, `rear`, `court` | Which walls have one. | front | front | front / front+side |
| `depth` | number, 1.2 to 5 | Metres, taken out of the outline. Narrower, or left out, where the plan is too tight. | 2.4 to 3 | 1.9 to 2.4 | 2.4 to 3 |
| `floors` | whole number, 1 to 5 | How many storeys have it. | 1 / 2 | 1 | 1 |
| `above` | `lean-to`, `rooms` | What is on top if the building is higher: its own roof, or rooms built out over it. Ignored if it reaches the top: the main roof covers it. | rooms | lean-to / rooms | lean-to |
| `tall` | `true`, `false` | Columns run the whole height with no floors between, as at the Dutch Museum. | no | no | no |
| `column` | `column-stout`, `column-square`, `column-tuscan`, `column-ionic`, `column-post` | Kind of column. Upper floors of an arcade use it too. | column-tuscan | column-stout / column-square | column-post / column-tuscan |
| `railing` | `none`, `railing-iron`, `railing-timber`, `balustrade` | Between the columns of upper floors. | balustrade | railing-timber / railing-iron | railing-timber |
| `valance` | `true`, `false` | Fretwork boards hanging between the columns, under the eaves. | no | no | yes |

## portico

| Parameter | Values | Meaning | civic | shophouse | bungalow |
|---|---|---|---|---|---|
| `columns` | `0`, `2`, `4`, `6`, `8` | Number of columns; 0 for no portico. | 4 / 6 | 0 | 0 / 2 |
| `column` | `column-tuscan`, `column-ionic`, `column-square`, `column-post` | Kind of column. | column-ionic / column-tuscan | column-tuscan | column-square |
| `floors` | whole number, 1 to 5 | Storeys that the columns span. | 2 | 1 | 1 |
| `depth` | number, 1.5 to 6 | Metres, taken out of the outline. Left out where the plan is too tight. | 2.8 to 3.4 | 2.4 | 2.6 |

## roof

| Parameter | Values | Meaning | civic | shophouse | bungalow |
|---|---|---|---|---|---|
| `shape` | `hip`, `gable`, `parapet` | Sloping on all sides, upright at the narrow ends, or low behind a parapet. | hip / parapet | gable / hip | hip |
| `pitch` | number, 15 to 50 | Degrees. Lowered on deep buildings so that the roof stays below 7.5 m. | 26 to 31 | 34 to 40 | 28 to 34 |
| `tiles` | `round`, `flat` | Half-round clay (Dutch period) or interlocking (British period). | flat | round | flat |
| `overhang` | number, 0 to 1.2 | Eaves beyond the wall, in metres. | 0.5 | 0.45 | 0.6 |
| `vents` | whole number, 0 to 5 | Louvred ventilators on the ridge. | 0 / 2 | 0 | 0 / 1 |

## parapet

Only with roof.shape parapet.

| Parameter | Values | Meaning | civic | shophouse | bungalow |
|---|---|---|---|---|---|
| `kind` | `balustrade`, `solid` | Turned balusters, or a wall. | balustrade | solid | solid |
| `urns` | `true`, `false` | Urns on the piers of the entrance front. | yes / no | no | no |
| `panel` | `true`, `false` | Raised panel with a wreath above the entrance. | no | yes | no |

## place

Where it stands. Copied into the model's metadata; the model itself always faces +Z with its origin in the middle of the plot.

| Parameter | Values | Meaning | civic | shophouse | bungalow |
|---|---|---|---|---|---|
| `lat` | number, -90 to 90 | WGS84, middle of the plot. |  |  |  |
| `lon` | number, -180 to 180 | WGS84, middle of the plot. |  |  |  |
| `bearing` | number, 0 to 360 | Compass direction the entrance faces, in degrees. |  |  |  |

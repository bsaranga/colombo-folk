# Layouts and map data

Every source ends up as the same thing: `plan.outline`, a list of corners in metres. `generate.py outline` prints a recipe with it, or writes files with `--save folder`.

| You have | Command |
|---|---|
| a building on OpenStreetMap | `outline osm w1164774105 r3524649` |
| a whole area of the map | `outline osm --within 6.9365,79.8495,6.9395,79.8555 --save folder` |
| a GeoJSON file | `outline geojson plots.geojson --save folder` |
| a drawing to scale (SVG) | `outline svg plan.svg` |
| a photo of a pen drawing | `outline sketch photo.jpg --width 24` |

`--type`, `--name` and `--force` (replace files) work with all of them. The type is a guess from tags and size: check it.

## How a plan is read

- The outline covers **everything on the plot**: verandahs and porticoes are taken out of it, not added. Only steps and eaves reach beyond.
- **Wall n** runs from corner n to corner n + 1, counting from 0.
- `front` is the wall with the entrance. On a corner plot give a list, entrance first: `[4, 5]`.
- `shared` walls touch a neighbour: no windows, no eaves, and a verandah gets an arch so the footpath runs through.
- `courts` are open yards, at least 2 m inside the outline.
- Nearly square corners are squared and steps under 0.7 m are dropped, so a rough drawing is fine.

## OpenStreetMap

Reads `data/region/clipped.osm.pbf` (the game's region) with `osmium` (`brew install osmium-tool`). To use another area, see [data/region/README.md](../../../data/region/README.md).

- **Ids:** on openstreetmap.org, click a building. *Way 1164774105* is `w1164774105`, *Relation 3524649* is `r3524649`.
- **`--within`** is south, west, north, east in degrees.
- **Front:** the wall facing the nearest street. If that is wrong, change `front` in the recipe and set `place.bearing` to match.
- **Shared walls** come from neighbouring buildings, **courts** from holes in the shape.
- **Height:** from `building:levels` and `height`, if tagged.
- **Place:** `lat`, `lon` and `bearing` are filled in, so the model can go back to its spot.

## GeoJSON

Polygons in longitude and latitude (WGS84), one building each. Optional properties: `name`, `building:levels`, `height` in metres, and `front`, the wall number as drawn. Without `front`, the nearest street in the region decides.

## SVG

Example: [drawings/corner-shop.svg](../drawings/corner-shop.svg).

- The largest closed shape is the outline. Closed shapes inside it are courts.
- The street is at the bottom, unless a line with class or id `front` lies on another wall. Lines `shared` mark shared walls.
- One unit is one metre. Otherwise add `--scale 0.01` (metres to a unit) or `--width 16` (metres across the outline).
- Straight lines only, and no transforms.

## Sketch

Example: [drawings/bungalow-sketch.jpg](../drawings/bungalow-sketch.jpg).

- Dark pen on plain paper, photographed from straight above, street at the bottom.
- Close the outline: a gap in the line lets the outside in. Rooms and notes are ignored.
- `--width` is required: metres across the whole outline.
- Courts and shared walls are not read. Add them to the recipe.

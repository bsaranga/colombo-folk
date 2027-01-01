# The map

The ground of the game comes from real map data, which `scripts/generate-map.py` reads. It is
drawn twice: in 3D for players (`scripts/generate-city.py`, [architecture.md](architecture.md#the-3d-city)),
and as a flat map for the studio ([land.md](land.md), [density.md](density.md)). Coordinates, features, `Start` and the ground colours
below are the same for both. The rest is about the flat map.

It is seen from straight above, north up, in three layers moved by the same camera:

- **The ground** comes from tiles in `web/wwwroot/map/`, generated offline.
- **The land**, districts, plots and parcels, is drawn on a canvas.
- **The names and the density** are rendered by the server into the page (`web/Views/studio/map.liquid`).

`Start` in `web/appsettings.json` sets the middle of the first view, and its width: 500 m for players, at
least 1,500 m in the studio. `Zoom` sets how close and how far the flat map goes: until 100 m of ground reaches
across the screen, and until 75% of the map's area is on screen. The view stops at the edges of the map.

Drag to pan, scroll or pinch to zoom. Drag or click the small map to move. From the keyboard: `+`, `-`,
Tab to a district, Enter, Escape.

## Coordinates

```
latitude, longitude  (WGS84)
  → easting, northing  (UTM zone 44N, EPSG:32644)
  → ground metres:  e = E − E0,  n = N − N0
  → flat map:       x = e,  y = −n        (SVG y points down)
```

E0 and N0 are `originE` and `originN` in `web/Data/world.json`.

The maths is in `scripts/geo_transform.py` (Python), `web/World/Projection.cs` (server) and
`web/wwwroot/js/studio/projection.js` (browser). Change them together. A test checks that the server
agrees with Python.

## Loading

The flat map asks only for what is on screen, plus a margin:

- **Tiles** come in three levels of detail (`LEVELS` in `scripts/generate-map.py`): the
  whole region in one file, then squares of 4,000 and 1,000 metres with more in them.
  Until a level has arrived, what is there from the others stays visible. The overview
  is fetched right after the first view, so zooming out never shows a gap.
- **Joining tiles.** Every path carries the number of its layer (`data-z`). The browser
  puts the same layer of all tiles in one group, rather than tile next to tile, so there
  are no seams.
- **Caching.** Every address contains a hash of the file (`/map/2/7-4.svg?v=3fa91c02ab`),
  added by `web/Rendering/Assets.cs`, or `| asset` in a template. The browser may keep the
  file for a year without asking again; a changed file has a new address.
- A file that fails to load is tried again after three seconds.

## How features are decided

- **Sea and land:** the region is cut along every `natural=coastline` line. OSM
  draws coastline with land on its left, which settles each piece, including
  islands and harbour basins.
- **Inland water:** mapped polygons (Beira Lake, Kelani river, wide canals) keep
  their true shape. Canals and streams that are only a line get their tagged
  width or a typical one. Culverts and small storage tanks are left out.
- **Wetland and beach** have their own colours. They are neither water nor park.
- **Roads** are as wide as their `width` or `lanes` tag says, or a typical width
  for their class. Zoomed out, each class has a minimum pixel width so it stays
  visible. Bridges are drawn over what they cross. Roads tagged as under
  construction, mostly in Port City, are drawn as unpaved tracks.
- **Outside the region** is a neutral colour, because it is not water.
- **Landmarks:** only those in `data/landmarks.json`, each with the OpenStreetMap ids of its
  footprints. How they look is in [`3d-experiments/landmarks/`](../3d-experiments/landmarks/README.md).

Ground polygons are simplified game geography, not legal plot boundaries.

## Changing things

| To change | Edit |
|---|---|
| Colours | `web/appsettings.json` (no rebuild needed, see below) |
| First view | `Start` in `web/appsettings.json` |
| Zoom limits of the flat map | `Zoom` in `web/appsettings.json` |
| Minimum road widths | `web/wwwroot/css/ground.css` (no rebuild needed) |
| What shows at which zoom, tile sizes | `LEVELS` in `scripts/generate-map.py` |
| Label styles | `web/wwwroot/css/map.css` (no rebuild needed) |
| Default road widths | `ROADS` in `scripts/generate-map.py` |
| Which OSM tags count as what | top of `scripts/extract-features.py` |
| Landmarks shown | `data/landmarks.json` |
| Names of suburbs | `data/suburbs.json` |

Rerun the scripts after the others. The generated files are overwritten each time.

## Colour schemes

`web/appsettings.json` holds the schemes, and `Map:Scheme` picks one. `day` names every
colour; the others list only what they change. Refresh the page to see an edit.

- **Daylight only.** The app checks the schemes when it starts, and refuses ground, water
  and plant colours that are too dark, as well as unknown names and values that are not
  colours. A mistake made while it runs shows as an error page until it is fixed.
- To try a scheme once: `Map__Scheme=monsoon dotnet watch --project web`.
- The colours of `day` are also written into `map/0/0-0.svg`, for browsers without
  JavaScript. Rerun `generate-map.py` after changing them.

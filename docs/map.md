# The map

Two SVGs stacked on top of each other and moved by the same camera:

- **Geography** is `web/wwwroot/map/geography.svg`, generated offline and cached.
  htmx loads it once the page is up.
- **The game world** is rendered by the server into the page
  (`web/Views/map.liquid`) from `web/Data/world.json`. Each landmark is a link.

Drag to pan, scroll or pinch to zoom, click or tap a landmark to select it.
From the keyboard: `+`, `-`, Tab to a landmark, Enter, Escape.

## Coordinates

```
latitude, longitude  (WGS84)
  → easting, northing  (UTM zone 44N, EPSG:32644)
  → ground metres:  e = E − E0,  n = N − N0
  → world:          x = (e − n) · ACROSS        ACROSS = 0.866
                    y = −(e + n) · UP           UP = 0.612   (SVG y points down)
```

- E0 and N0 are `originE` and `originN` in `world.json`, and on `#stage` in the page.
- North is up-left and east is up-right.
- The camera looks down at 45 degrees, without perspective. A steeper view would hide
  less of the streets behind buildings but show mostly roofs.
- Something h metres tall rises h · 0.866 (`RISE`), and hides h metres of ground behind it.
- A wall square to the grid runs at 35.3 degrees on screen.
- It reverses exactly: `e = (x / ACROSS − y / UP) / 2`, `n = (−x / ACROSS − y / UP) / 2`.

The maths is in `scripts/geo_transform.py` (Python) and `web/wwwroot/js/projection.js`
(browser, for the coordinate readout). Change them together. The server's copy
is `web/World/Projection.cs`, which places buildings; a test checks it agrees.
Changing the angle also means redrawing every building picture.

The camera is separate: `map.js` moves and scales `#geography` and `#world` together.

## Layers

| Group | Contents | Drawn in |
|---|---|---|
| `#geography` › `#slab` | front edge of the board | world units |
| `#geography` › `#ground` | sea, land, ground cover, water, boundary, rail, roads | ground metres, projected by one matrix |
| `#geography` › `#trees` | trees mapped in OSM | world units |
| `#landmarks` | the initial buildings | world units |
| `#properties` | buildings from `web/Data/buildings.json` | world units |
| `#decorations` | empty, for the game | world units |
| `#labels` | landmark and suburb names | world units |
| `#interactions` | empty, for the game. The selection ring is part of each landmark | world units |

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
- **Landmarks:** only those in `data/landmarks.json`, on their real footprints. `picture`
  names the painting to show, on the landmark or on each of its parts. Without one, the
  footprint is drawn as a plain block.
  Heights come from OSM where tagged and are estimates otherwise. They are true
  scale up close and enlarged when zoomed out.

Ground polygons are simplified game geography, not legal plot boundaries.

## Changing things

| To change | Edit |
|---|---|
| Colours | `web/appsettings.json` (no rebuild needed, see below) |
| Minimum road widths, zoom levels for detail | `scripts/map-style.css` |
| Landmark and label styles | `web/wwwroot/css/map.css` (no rebuild needed) |
| Default road widths | `ROADS` in `scripts/generate-map.py` |
| Which OSM tags count as what | top of `scripts/extract-features.py` |
| Landmarks shown | `data/landmarks.json` |

Rerun the scripts after the others. The generated files are overwritten each time.

## Colour schemes

`web/appsettings.json` holds the schemes, and `Map:Scheme` picks one. `day` names every
colour; the others list only what they change. Refresh the page to see an edit.

- **Daylight only.** The app checks the schemes when it starts, and refuses ground, water
  and plant colours that are too dark, as well as unknown names and values that are not
  colours. A mistake made while it runs shows as an error page until it is fixed.
- **`Pictures`** shifts the landmark paintings to match: `Hue` in degrees (-30 to 30),
  `Saturation` (0.5 to 1.5) and `Value`, the brightness (0.85 to 1.15). The browser does
  this with CSS filters, which come close to a true HSV shift but are not identical.
- To try a scheme once: `Map__Scheme=monsoon dotnet watch --project web`.
- The colours of `day` are also written into `geography.svg`, for browsers without
  JavaScript. Rerun `generate-map.py` after changing them.

## Painting a landmark

The landmark pictures are painted on this computer over simple 3D models. The model
fixes the shape, angle and scale; the painting adds the surface.

1. Add the landmark to `data/landmarks.json` and rerun `extract-features.py` for its footprint.
2. Build a model of it in `scripts/landmark-guides.py` from the solids in `scripts/solid.py`,
   with a prompt that says what it is made of. Run it to draw the guide.
3. `scripts/paint-guides.py <folder> [name]` paints the guides with FLUX.2 klein 4B through
   [mflux](https://github.com/filipstrand/mflux) (Apple silicon, about a minute and 10 GB of
   memory each). Set `MFLUX` if the program is installed somewhere else.
4. `scripts/cut-out.py <folder> [name]` removes the background, lists the picture in
   `data/assets/sprites.json` and says how far the painting strays from the guide.
5. Run `scripts/prepare-sprites.py`, set `picture` in `data/landmarks.json`, rerun
   `scripts/generate-map.py` and restart the app.

Steps 2 to 5 need Pillow, numpy, scipy and shapely. Heights and details were judged from
photographs, so the pictures are a likeness, not a survey.

## Adding a building picture made elsewhere

1. Describe its shape in `scripts/draw-guides.py` and run it (needs Pillow). This draws
   a plain guide at the exact angle and prints its ground corners.
2. Have an image model paint over the guide. Angles given only in words are not
   followed. Save the transparent result in `data/assets/`.
3. Add it to `data/assets/sprites.json`: the pixel positions of its left, front and
   right ground corners, and the length in metres of the left-hand wall. Without a
   guide, judge that length by the doors, which should come out 2 to 3 m tall.
4. Run `python3 scripts/prepare-sprites.py`. It corrects small errors in the angle,
   sets the scale and warns if the picture does not fit.
5. Place it in `web/Data/buildings.json` with the latitude and longitude of the
   middle of its plot, then restart the app. For a landmark, set `picture` in
   `data/landmarks.json` instead and rerun `generate-map.py`.

Fronts face west unless the picture was drawn turned. For a turned building, set
`turn` in `sprites.json` to its rotation in degrees, anticlockwise, and give the guide the same `turn`.

# Colombo Folk

A persistent multiplayer GPS city game set in Colombo, Sri Lanka. So far it has
the city in 3D: real streets, water, hills and plots, with colonial buildings in four districts, sixteen landmarks and 300,000 trees.

| Document | What it covers |
|---|---|
| [`specifications/spec.md`](specifications/spec.md) | The whole game |
| [`docs/world.md`](docs/world.md) | The period, the feel of each district, the landmarks and what comes next |
| [`docs/architecture.md`](docs/architecture.md) | How the app is put together, and how to add a feature |
| [`docs/map.md`](docs/map.md) | The ground, its coordinates and colours, and the studio's flat map |
| [`docs/terrain.md`](docs/terrain.md) | The land in 3D: hills, streets, water and trees |
| [`docs/land.md`](docs/land.md) | The studio: naming districts and dividing the land into plots and parcels |
| [`docs/density.md`](docs/density.md) | The studio: hotspots, where the first buildings go |
| [`specifications/task-0.md`](specifications/task-0.md), [`specifications/task-1.md`](specifications/task-1.md) | The original briefs for the region and the map |

## Architectural philosophy

- **Open web standards first.** No React, no virtual DOM, no extensive client-side state
  management, and no other bloated JavaScript library or framework. We keep development
  minimal, and we are happy to reinvent the wheel when there is a good reason to.
- **HATEOAS as far as possible, in 3D too.** Most application state lives in the
  hypertext itself. The only state kept on the client is a few user preferences and settings, in
  cookies. If you are a contributor, please read
  [*Hypermedia Systems*](https://hypermedia.systems/) by Carson Gross, Adam Stepinski and
  Deniz Akşimşek.
- **three.js is the game renderer, and only that.** It draws the city that the server's
  HTML describes. Tapping a building follows a link, like anywhere else on the web. We chose
  3D because generating models costs less than generating many pictures of each building,
  and a 3D city has far more wow.
- **Web Components for sophisticated client-side behaviour.** Anything beyond links, forms
  and htmx is wrapped in a custom element, the 3D city included.
- **REST as Roy Fielding intended it**, or at least we strive for it. See
  [his dissertation](https://ics.uci.edu/~fielding/pubs/dissertation/rest_arch_style.htm).
- **Boring technology, pushed hard.** We want to see how far it can take us.

The buildings come from the generator in `3d-experiments/`, landmarks from
[`3d-experiments/landmarks/`](3d-experiments/landmarks/README.md).

[`docs/architecture.md`](docs/architecture.md) shows what this means in the code.

## Game development

- **One distinct visual style.** Everything in the game must look as if it belongs to the
  same world. Style guides will come later.
- **Generated assets must comply with our visual prompting guidelines**, whichever tool or
  model makes them. Until those are written, check assets against the period and the
  districts in [`docs/world.md`](docs/world.md).

## Run it

Needs the .NET 10 SDK.

```bash
dotnet watch --project web       # http://localhost:5090
dotnet run --project web --launch-profile network   # also for phones on the same Wi-Fi; they can then use the studio too
dotnet test ColomboFolk.slnx
python3 scripts/test_land.py           # plots and parcels
python3 scripts/test_city.py           # what stands where in the 3D city
python3 scripts/test_terrain.py        # its hills, streets and trees
```

## Make the city

The last two steps are needed once after cloning, because the 3D city (430 MB) and the plots and parcels are not in git. The
others only when the region, the OpenStreetMap data or the drawing changes. Needs
`osmium-tool` (`brew install osmium-tool`) and `pip install shapely numpy scipy pillow jsonschema`.

```bash
scripts/download-osm.sh              # once: Geofabrik Sri Lanka extract, ~145 MB
scripts/clip-region.sh               # cut it down to the region
python3 scripts/extract-features.py  # sort it into data/region/features/*.geojson
python3 scripts/extract-relief.py    # heights, from Copernicus: data/region/relief.png
python3 scripts/generate-map.py      # web/Data/world.json, and the studio's flat map in web/wwwroot/map/
python3 scripts/generate-land.py     # plots and parcels for the studio: web/Data/land.json
python3 scripts/generate-city.py     # the 3D city, built on those plots: web/wwwroot/city/ and web/Data/city.json
python3 scripts/draw-instruments.py  # the compass and the frame of the small map: web/wwwroot/instruments/ (in git)
```

Restart the app afterwards: it reads `world.json` and `city.json` at startup. Colours, zoom limits and
minimum road widths need no rebuild; [`docs/map.md`](docs/map.md) says where each is set.

## Region

`data/region/playable-area.geojson` is the boundary drawn by the project owner,
in WGS84. It is a polygon, not a box: about 91 km², of which 54 km² is land.
It runs from the Kelani river mouth south to Wellawatte, and from the harbour and
Port City east to Rajagiriya and Nawala. Its bounding box is
79.8032–79.9090° E, 6.8763–6.9814° N.

To change it, run `python3 -m http.server 8765` here, open
<http://localhost:8765/tools/region-select/>, redraw it, save the export over that
file and rebuild.

## Folders

```
web/                  the app (ASP.NET Core, Liquid templates, htmx)
tests/                tests that run the app in memory
scripts/              the offline map pipeline (Python)
data/landmarks.json   names and texts of landmarks, by OpenStreetMap id
data/districts.json   the districts, as decided in the studio
data/hotspots.json    where the first buildings gather, also from the studio
data/placed.json      which plots get a building of our own, such as the Harbour Office
data/suburbs.json     names of suburbs, and what they are known for
data/region/          boundary, clipped extract, extracted layers
data/osm/             country extract
tools/region-select/  region picker (uses Leaflet; the app does not)
```

## Attribution

Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors,
[ODbL](https://opendatacommons.org/licenses/odbl/1-0/), from the
[Geofabrik Sri Lanka extract](https://download.geofabrik.de/asia/sri-lanka.html).

## License

All rights reserved. See [`LICENSE.md`](LICENSE.md). Third-party materials, including the
map data above, keep their own licences.

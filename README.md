# Colombo Folk

A persistent multiplayer GPS city game set in Colombo, Sri Lanka. So far it has
the map: real Colombo geography drawn as a city-builder board seen from above at an angle.

| Document | What it covers |
|---|---|
| [`specifications/spec.md`](specifications/spec.md) | The whole game |
| [`docs/architecture.md`](docs/architecture.md) | How the app is put together, and how to add a feature |
| [`docs/map.md`](docs/map.md) | How the map is drawn, its coordinates and layers |
| [`specifications/task-0.md`](specifications/task-0.md), [`specifications/task-1.md`](specifications/task-1.md) | The original briefs for the region and the map |

## Run it

Needs the .NET 10 SDK.

```bash
dotnet watch --project web       # http://localhost:5090
dotnet test ColomboFolk.slnx
```

## Rebuild the map

Only needed when the region, the OpenStreetMap data or the drawing changes. Needs
`osmium-tool` (`brew install osmium-tool`) and `shapely` 2 (`pip install shapely`).

```bash
scripts/download-osm.sh              # once: Geofabrik Sri Lanka extract, ~145 MB
scripts/clip-region.sh               # cut it down to the region
python3 scripts/extract-features.py  # sort it into data/region/features/*.geojson
python3 scripts/generate-map.py      # draw web/wwwroot/map/geography.svg and web/Data/world.json
```

To change only colours or road widths, rerun just the last step. Restart the app
afterwards: it reads `world.json` at startup.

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
scripts/              the offline map pipeline (Python), and map-style.css
data/landmarks.json   the few buildings shown, by OpenStreetMap id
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

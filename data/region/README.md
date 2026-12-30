# Region selection

This folder holds the **authoritative playable-area boundary** for Colombo Commons.

| File | Purpose |
|------|---------|
| `playable-area.geojson` | The region polygon drawn by the project owner. WGS84 `[longitude, latitude]`. **Required** before clipping OSM data. |
| `clipped.osm.pbf` | OSM extract cut about 650 m outside the polygon, so nothing crossing the edge is lost (generated). |
| `features/` | One GeoJSON file per map layer, trimmed to the exact polygon (generated). |

## How to create `playable-area.geojson`

1. Start the selector:
   ```bash
   # from the repository root
   python3 -m http.server 8765
   # then open http://localhost:8765/tools/region-select/
   ```
2. Click the map to place boundary points around the playable area of Colombo.
3. Drag points to adjust. Right-click (or Delete key) removes a point. Click a yellow mid-edge marker to insert a point.
4. Press **Export GeoJSON**.
5. Save the downloaded file here as:
   ```
   data/region/playable-area.geojson
   ```

Coordinates stay in original WGS84 (`EPSG:4326`), stored as GeoJSON `[lng, lat]`.

Do **not** replace this polygon with its bounding box. Clipping must use the polygon geometry.

## Why a polygon (not a bbox)

The playable area will follow interesting geography — waterfront, specific
neighbourhoods, roads that act as natural edges. A bounding box would include
large irrelevant areas and would not be the owner's real intent. All later
extraction and map generation read this file, so regeneration is consistent.

## Region selection: user-defined boundary

Do not choose or assume the playable region.

The playable geographic area will be defined manually by the project owner.

Before processing the OSM data, provide a simple way for the project owner to select the region of Colombo to include.

### Requirements

- Display an interactive geographic map of Colombo using OpenStreetMap data.
- Allow the user to draw a polygon around the intended playable area.
- Allow polygon points to be moved, added and removed.
- Display the selected boundary clearly.
- Allow the user to export the selection as a GeoJSON file.
- Preserve the polygon's original WGS84 longitude/latitude coordinates.
- Include the selected boundary in the generated map so its extent can be verified.

The GeoJSON polygon will become the authoritative boundary for all subsequent geographic extraction and map generation.

### Data processing

Use the selected GeoJSON polygon to clip the OSM dataset.

Only extract and render geographic features that intersect the selected region, with appropriate handling of roads that cross the boundary.

Do not replace the polygon with its bounding box for final clipping.

Keep the original GeoJSON file in the project so the map can be regenerated consistently.

### Important

The region-selection interface is a preparation tool, not part of the eventual game.

Do not introduce a permanent dependency on a mapping library into the game renderer merely to support this selection workflow. A temporary standalone selection tool is perfectly acceptable.

# Task 1: Build the Colombo Isometric Map Foundation

## Objective

Build a static, browser-rendered isometric map of a selected subset of Colombo, Sri Lanka, using real geographic data from OpenStreetMap (OSM).

The result should look like the foundation of a city-building game: actual Colombo roads, intersections, waterways and green spaces, but initially a mostly barren landscape with only a handful of buildings.

Players will eventually develop and beautify this city by purchasing, constructing, upgrading and decorating properties. Design the map with that future in mind.

**This task is strictly about the map foundation. Do not implement game mechanics, accounts, multiplayer, properties, economies, or other gameplay systems.**

## Technical constraints

Keep the implementation deliberately simple.

- HTML, CSS and vanilla JavaScript only.
- No React, Vue, Angular or other frontend frameworks.
- No TypeScript.
- No Vite, Webpack or other frontend build tools.
- Use SVG for map rendering.
- Do not use Leaflet, MapLibre, Google Maps or other conventional interactive map libraries.
- Do not introduce a runtime GIS server or complex infrastructure.
- Use scripts and command-line GIS tools for offline data preparation where necessary.
- The finished map should be served as ordinary static files.

Prefer readable, maintainable code over abstractions or elaborate architecture.

## 1. Geographic source data

Use OpenStreetMap as the geographic source.

Obtain Sri Lankan OSM data from:

https://download.geofabrik.de/asia/sri-lanka.html

Use the country extract and clip it to a small, clearly defined area of Colombo.

Do not process or render the entire country in the browser.

Choose a reasonably small initial area that is large enough to demonstrate several roads, intersections, blocks and geographic features. Document the selected bounding box and why it was chosen.

Use an offline preprocessing workflow. Suitable tools include GDAL/OGR, osmium and other lightweight command-line utilities. Select the simplest practical combination.

Retain the original source data and document the extraction steps so the map can be regenerated later.

## 2. Geographic features to extract

Extract and preserve the geometry of:

- Roads and streets.
- Road intersections.
- Waterways, canals and water bodies.
- Parks and green spaces.
- Coastline, where applicable.
- A small selection of recognisable landmarks.

Road geometry is particularly important. Roads must follow their actual geographic paths rather than being approximated by a manually designed grid.

Classify roads into a few visual categories, such as:

- Major roads.
- Secondary roads.
- Local roads.
- Minor streets and paths.

You do not need to reproduce every OSM feature. Prioritise the features that make the area geographically recognisable.

## 3. Coordinate system and isometric projection

The source data uses geographic coordinates (latitude and longitude).

Convert the extracted geometries into a local metric coordinate system before rendering.

Use WGS84 / UTM Zone 44N (EPSG:32644) as the initial projected coordinate system.

Apply a consistent isometric transformation to every geographic feature.

For example:

    X = (E - N) * cos(30°)
    Y = (E + N) * sin(30°)

Where:
- E is the projected easting.
- N is the projected northing.
- X and Y are the transformed isometric coordinates.

Apply the necessary scale, translation and SVG Y-axis inversion when generating the final SVG.

The exact orientation and visual angle can be adjusted to achieve a good result, but all features must use the same transformation.

**Important:** The map must remain geographically consistent. Roads, landmarks, waterways and future player-created objects must all share the same underlying coordinate system and projection.

Do not independently position objects by eye.

Document the transformation and ensure it can be reversed sufficiently to map a screen position back to an approximate geographic location.

## 4. The visual design

The map should resemble the foundation of a stylised isometric city-building game.

It should not look like a conventional navigation map.

The geographic layer should provide the physical structure of the city, but the initial game world should feel largely undeveloped.

Visual treatment:

- Roads should be clearly distinguishable and form the primary structure of the map.
- Waterways and coastline should be visually distinct.
- Parks and green spaces should have a subtle natural appearance.
- Land between roads should be represented as developable urban space.
- Buildings should be sparse.
- Include only a few initial buildings or landmarks to establish scale and visual context.

Do not render every existing building footprint from OSM as a visible building. The game starts with a mostly barren city, even though the geographic foundation represents real Colombo.

Existing building information may be retained in the underlying geographic dataset for future use, but it should not automatically populate the initial visual map.

Avoid excessive detail. Prioritise legibility and a coherent visual style.

## 5. Separate geography from the game world

This distinction is fundamental to the architecture.

The geographic foundation is relatively static. The game world will evolve as players develop it.

Structure the SVG so these concerns are separated.

For example:

    <svg>
        <g id="geography">
            <!-- Roads, water, parks, coastline -->
        </g>

        <g id="landmarks">
            <!-- Selected recognisable landmarks -->
        </g>

        <g id="properties">
            <!-- Future player-owned buildings -->
        </g>

        <g id="decorations">
            <!-- Future player-created visual customisations -->
        </g>

        <g id="interactions">
            <!-- Selection indicators and visual feedback -->
        </g>
    </svg>

The first implementation only needs to populate the geography and landmarks layers, plus a few initial buildings.

Keep the other layers available for future development.

Do not tightly couple the static geographic SVG to the future game backend.

## 6. Map interaction

Implement basic interaction using vanilla JavaScript.

The map should support:

- Panning by dragging.
- Zooming using the mouse wheel.
- Selecting a visible building or landmark.
- A basic visual indication of the selected object.
- Sensible zoom limits.
- Usable behaviour on desktop and mobile touch screens.

Use SVG transforms or an equivalent simple approach.

Avoid introducing a large interaction library.

The map should occupy the available viewport and remain usable on mobile screens.

## 7. Future geographic and gameplay considerations

Do not implement these features yet, but avoid design decisions that would make them difficult later.

- The player will use GPS to interact with real-world locations.
- Geographic locations must remain aligned with the real world.
- Future properties will be positioned using geographic coordinates, not arbitrary screen coordinates.
- Players must eventually be prevented from building on roads, waterways, parks and other restricted geographic areas.
- Some areas will be designated as developable game plots.
- Real landmarks may have special game properties.
- Player-created buildings and decorations must be renderable independently of the geographic foundation.
- The map may eventually be divided into geographic chunks if the playable area grows.

Do not assume OSM building footprints or land-use polygons are legal cadastral parcel boundaries. We are building simplified game plots, not a property-registration system.

## 8. Deliverables

Produce:

1. A working static browser prototype.
2. The generated SVG map.
3. The processed geographic data used to generate the map, where practical.
4. The scripts or commands needed to regenerate the map from the original OSM extract.
5. A short README documenting:
   - The selected Colombo bounding box.
   - The OSM source and attribution.
   - The tools used.
   - The geographic extraction process.
   - The coordinate reference system.
   - The isometric transformation.
   - How to regenerate the SVG.
   - How the SVG layers are organised.

The prototype should run locally using a simple static HTTP server.

## 9. Acceptance criteria

The task is complete when:

- The map depicts actual roads and intersections from the selected Colombo area.
- Major geographic features are recognisable and correctly positioned relative to one another.
- The isometric projection is consistent across all geographic features.
- The result looks like a stylised city-building game rather than a conventional map.
- The initial city is mostly barren, with only a few buildings.
- Panning, zooming and basic selection work.
- The geographic and game-world SVG layers are separated.
- The map is usable on desktop and mobile.
- The geographic dataset and SVG can be regenerated using documented steps.
- No frontend framework, build pipeline, map-rendering library or runtime GIS infrastructure has been introduced.

## 10. Suggested implementation order

Work in small, verifiable steps:

1. Download the Sri Lankan OSM extract.
2. Define and document the initial Colombo bounding box.
3. Extract the relevant roads, waterways, green spaces and landmarks.
4. Inspect the extracted geometry before doing any rendering.
5. Convert the geometry to EPSG:32644.
6. Implement the isometric coordinate transformation.
7. Generate a basic SVG containing roads and geographic features.
8. Verify the resulting geometry against the real Colombo area.
9. Add the visual styling and sparse initial buildings.
10. Add panning, zooming and selection.
11. Test on desktop and mobile.
12. Document the complete regeneration process.

Do not skip directly to visual polish before verifying geographic correctness.

## Important implementation principle

The map is not a fictional city map inspired by Colombo. It is a stylised representation of actual Colombo geography.

The roads and geographic features establish the physical structure of the game world. The buildings, properties, infrastructure and decorations will eventually be created and developed by players.

Keep that separation clear throughout the implementation.

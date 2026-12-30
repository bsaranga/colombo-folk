/* Colombo playable-region polygon editor.
   Temporary preparation tool — not part of the game renderer. */

(function () {
  "use strict";

  const COLOMBO_CENTER = [6.9271, 79.8612]; // lat, lng
  const DEFAULT_ZOOM = 13;
  const MIN_ZOOM = 11;
  const MAX_ZOOM = 18;

  const map = L.map("map", {
    center: COLOMBO_CENTER,
    zoom: DEFAULT_ZOOM,
    minZoom: MIN_ZOOM,
    maxZoom: MAX_ZOOM,
    zoomControl: true,
    worldCopyJump: false,
  });

  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: MAX_ZOOM,
    attribution:
      '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);

  // Polygon vertices as [lat, lng] in WGS84.
  /** @type {[number, number][]} */
  let vertices = [];

  let polygonLayer = null;
  let outlineLayer = null;
  let vertexMarkers = [];
  let insertMarkers = [];
  let selectedVertex = null;

  const statusEl = document.getElementById("status");
  const coordsEl = document.getElementById("coords");
  const btnUndo = document.getElementById("btn-undo");
  const btnClear = document.getElementById("btn-clear");
  const btnImport = document.getElementById("btn-import");
  const btnExport = document.getElementById("btn-export");
  const fileImport = document.getElementById("file-import");

  function setStatus(message, kind) {
    statusEl.textContent = message;
    statusEl.className = "status" + (kind ? " " + kind : "");
  }

  function formatCoord(lat, lng) {
    return (
      lat.toFixed(6) +
      ", " +
      lng.toFixed(6) +
      "  (lat, lng)"
    );
  }

  function updateCoordsDisplay() {
    if (vertices.length === 0) {
      coordsEl.textContent = "No vertices yet.";
      return;
    }
    const lines = vertices.map(function (p, i) {
      return (
        String(i + 1).padStart(2, " ") +
        "  " +
        formatCoord(p[0], p[1])
      );
    });
    coordsEl.textContent = lines.join("\n");
  }

  function latLngsToLatLng() {
    return vertices.map(function (p) {
      return L.latLng(p[0], p[1]);
    });
  }

  function clearLayers() {
    if (polygonLayer) {
      map.removeLayer(polygonLayer);
      polygonLayer = null;
    }
    if (outlineLayer) {
      map.removeLayer(outlineLayer);
      outlineLayer = null;
    }
    vertexMarkers.forEach(function (m) {
      map.removeLayer(m);
    });
    insertMarkers.forEach(function (m) {
      map.removeLayer(m);
    });
    vertexMarkers = [];
    insertMarkers = [];
    selectedVertex = null;
  }

  function makeVertexIcon() {
    return L.divIcon({
      className: "region-vertex",
      html:
        '<div style="width:12px;height:12px;border-radius:50%;background:#3d9cf0;border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,0.45);"></div>',
      iconSize: [12, 12],
      iconAnchor: [6, 6],
    });
  }

  function makeInsertIcon() {
    return L.divIcon({
      className: "region-insert",
      html:
        '<div style="width:8px;height:8px;border-radius:50%;background:#f0c36d;border:1px solid #fff;opacity:0.85;"></div>',
      iconSize: [8, 8],
      iconAnchor: [4, 4],
    });
  }

  function onVertexDragEnd(index, e) {
    const latlng = e.target.getLatLng();
    vertices[index] = [latlng.lat, latlng.lng];
    render();
    setStatus("Moved point " + (index + 1) + " to " + formatCoord(latlng.lat, latlng.lng));
  }

  function removeVertex(index) {
    if (index < 0 || index >= vertices.length) return;
    vertices.splice(index, 1);
    render();
    setStatus("Removed point " + (index + 1) + ". " + vertices.length + " point(s) remain.");
  }

  function insertVertex(afterIndex, latlng) {
    const next = [latlng.lat, latlng.lng];
    vertices.splice(afterIndex + 1, 0, next);
    render();
    setStatus("Inserted point after " + (afterIndex + 1) + ": " + formatCoord(next[0], next[1]));
  }

  function render() {
    clearLayers();

    if (vertices.length === 0) {
      btnUndo.disabled = true;
      btnClear.disabled = true;
      btnExport.disabled = true;
      updateCoordsDisplay();
      return;
    }

    btnUndo.disabled = false;
    btnClear.disabled = false;

    const latlngs = latLngsToLatLng();

    if (vertices.length >= 3) {
      polygonLayer = L.polygon(latlngs, {
        color: "#3d9cf0",
        weight: 3,
        fillColor: "#3d9cf0",
        fillOpacity: 0.22,
        dashArray: "8 5",
      }).addTo(map);

      outlineLayer = L.polygon(latlngs, {
        color: "#d8ecff",
        weight: 1.5,
        opacity: 0.7,
        fill: false,
        interactive: false,
      }).addTo(map);

      btnExport.disabled = false;
    } else {
      outlineLayer = L.polyline(latlngs, {
        color: "#3d9cf0",
        weight: 2.5,
        dashArray: "6 4",
      }).addTo(map);
      btnExport.disabled = true;
    }

    // Draggable vertices
    vertices.forEach(function (pt, index) {
      const marker = L.marker([pt[0], pt[1]], {
        icon: makeVertexIcon(),
        draggable: true,
        keyboard: true,
        title: "Point " + (index + 1),
      }).addTo(map);

      marker.on("dragstart", markSuppressMapClick);
      marker.on("dragend", function (e) {
        markSuppressMapClick();
        onVertexDragEnd(index, e);
      });

      marker.on("contextmenu", function (e) {
        L.DomEvent.stop(e);
        removeVertex(index);
      });

      marker.on("click", function () {
        selectedVertex = index;
        setStatus(
          "Selected point " +
            (index + 1) +
            ". Right-click or press Delete to remove it."
        );
      });

      vertexMarkers.push(marker);
    });

    // Insert markers at midpoints of edges
    if (vertices.length >= 2) {
      for (let i = 0; i < vertices.length; i++) {
        const a = vertices[i];
        const b = vertices[(i + 1) % vertices.length];
        // Only show midpoint inserters on the last edge when the shape is still open
        // (fewer than 3 points) or on all edges once closed.
        if (vertices.length < 3 && i !== 0) continue;

        const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
        const insertMarker = L.marker(mid, {
          icon: makeInsertIcon(),
          interactive: true,
          keyboard: false,
          zIndexOffset: -50,
          title: "Insert point",
        }).addTo(map);

        (function (afterIndex) {
          insertMarker.on("click", function (e) {
            L.DomEvent.stop(e);
            markSuppressMapClick();
            insertVertex(afterIndex, e.latlng);
          });
        })(i);

        insertMarkers.push(insertMarker);
      }
    }

    updateCoordsDisplay();
    updateStatusFromCount();
  }

  function updateStatusFromCount() {
    if (vertices.length === 0) {
      setStatus("Click the map to place the first boundary point.");
    } else if (vertices.length < 3) {
      setStatus(
        vertices.length +
          " point(s) placed. Keep clicking to define the boundary.",
        "warn"
      );
    } else {
      setStatus(
        vertices.length +
          " points. Polygon ready — export when the boundary looks correct.",
        "ok"
      );
    }
  }

  function onMapClick(e) {
    const next = [e.latlng.lat, e.latlng.lng];
    vertices.push(next);
    render();
    setStatus("Added point " + vertices.length + ": " + formatCoord(next[0], next[1]));
  }

  // Suppress map clicks immediately after a marker drag so moving a point
  // does not also append a new vertex.
  let suppressMapClick = false;

  function markSuppressMapClick() {
    suppressMapClick = true;
    window.setTimeout(function () {
      suppressMapClick = false;
    }, 50);
  }

  map.on("click", function (e) {
    if (suppressMapClick) return;
    onMapClick(e);
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Delete" || e.key === "Backspace") {
      if (document.activeElement && /input|textarea/i.test(document.activeElement.tagName)) {
        return;
      }
      if (selectedVertex !== null && vertices.length > 0) {
        e.preventDefault();
        removeVertex(selectedVertex);
      }
    }
    if (e.key === "Escape") {
      selectedVertex = null;
      updateStatusFromCount();
    }
    if ((e.key === "z" || e.key === "Z") && (e.metaKey || e.ctrlKey)) {
      e.preventDefault();
      undoLastPoint();
    }
  });

  function undoLastPoint() {
    if (vertices.length === 0) return;
    const removed = vertices.pop();
    render();
    setStatus("Undid point " + formatCoord(removed[0], removed[1]));
  }

  function clearPolygon() {
    if (vertices.length === 0) return;
    if (!window.confirm("Clear the entire boundary polygon?")) return;
    vertices = [];
    render();
    setStatus("Polygon cleared. Click to start again.");
  }

  function ringFromVertices() {
    // GeoJSON is [lng, lat]; close the ring.
    const ring = vertices.map(function (p) {
      return [p[1], p[0]];
    });
    ring.push(ring[0].slice());
    return ring;
  }

  function toGeoJSON() {
    const ring = ringFromVertices();
    return {
      type: "Feature",
      properties: {
        name: "Colombo playable region",
        created_at: new Date().toISOString(),
        source: "tools/region-select",
        crs: "WGS84 (EPSG:4326), coordinates as [longitude, latitude]",
      },
      geometry: {
        type: "Polygon",
        coordinates: [ring],
      },
    };
  }

  function exportGeoJSON() {
    if (vertices.length < 3) {
      setStatus("Need at least 3 points to export a polygon.", "warn");
      return;
    }
    const feature = toGeoJSON();
    const blob = new Blob([JSON.stringify(feature, null, 2) + "\n"], {
      type: "application/geo+json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const stamp = new Date().toISOString().replace(/[:.]/g, "-");
    a.href = url;
    a.download = "playable-area-" + stamp + ".geojson";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);

    setStatus(
      "Exported playable-area GeoJSON (" +
        vertices.length +
        " vertices, WGS84). Copy it into data/region/playable-area.geojson.",
      "ok"
    );
  }

  function findPolygonFeature(geojson) {
    if (!geojson) return null;
    if (geojson.type === "FeatureCollection") {
      for (let i = 0; i < geojson.features.length; i++) {
        const found = findPolygonFeature(geojson.features[i]);
        if (found) return found;
      }
      return null;
    }
    if (geojson.type === "Feature") {
      const geom = geojson.geometry;
      if (!geom) return null;
      if (geom.type === "Polygon") return geom;
      if (geom.type === "MultiPolygon" && geom.coordinates && geom.coordinates.length) {
        return { type: "Polygon", coordinates: geom.coordinates[0] };
      }
      return null;
    }
    if (geojson.type === "Polygon") return geojson;
    if (geojson.type === "MultiPolygon" && geojson.coordinates && geojson.coordinates.length) {
      return { type: "Polygon", coordinates: geojson.coordinates[0] };
    }
    return null;
  }

  function importGeoJSONFile(file) {
    const reader = new FileReader();
    reader.onload = function () {
      try {
        const data = JSON.parse(String(reader.result));
        const poly = findPolygonFeature(data);
        if (!poly || !poly.coordinates || !poly.coordinates[0]) {
          setStatus("No Polygon/MultiPolygon geometry found in the file.", "warn");
          return;
        }
        // Drop the closing vertex if present; the editor closes automatically.
        const ring = poly.coordinates[0].slice();
        if (
          ring.length > 1 &&
          ring[0][0] === ring[ring.length - 1][0] &&
          ring[0][1] === ring[ring.length - 1][1]
        ) {
          ring.pop();
        }
        vertices = ring.map(function (c) {
          return [c[1], c[0]]; // [lat, lng]
        });
        render();
        if (vertices.length >= 3) {
          const bounds = L.latLngBounds(latLngsToLatLng());
          map.fitBounds(bounds.pad(0.2));
        }
        setStatus(
          "Imported " + vertices.length + " vertices from " + file.name + ".",
          "ok"
        );
      } catch (err) {
        setStatus("Failed to parse GeoJSON: " + err.message, "warn");
      }
    };
    reader.readAsText(file);
  }

  btnUndo.addEventListener("click", undoLastPoint);
  btnClear.addEventListener("click", clearPolygon);
  btnExport.addEventListener("click", exportGeoJSON);
  btnImport.addEventListener("click", function () {
    fileImport.click();
  });
  fileImport.addEventListener("change", function () {
    const file = fileImport.files && fileImport.files[0];
    if (file) importGeoJSONFile(file);
    fileImport.value = "";
  });

  // Touch: long-press on a vertex removes it (mobile has no right-click).
  let longPressTimer = null;
  map.on("mousedown touchstart", function (e) {
    if (e.originalEvent && e.originalEvent.target && e.originalEvent.target.classList) {
      if (e.originalEvent.target.classList.contains("region-vertex")) return;
    }
    clearTimeout(longPressTimer);
  });
  map.on("mouseup touchend", function () {
    clearTimeout(longPressTimer);
  });

  render();
  setStatus("Click the map to place the first boundary point.");
})();

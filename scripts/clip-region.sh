#!/usr/bin/env bash
# Cut the Sri Lanka OSM extract down to the playable region.
#
#   scripts/clip-region.sh
#
# in:   data/osm/sri-lanka-latest.osm.pbf, data/region/playable-area.geojson
# out:  data/region/clipped.osm.pbf
#
# The cut is made ~650 m OUTSIDE the polygon. osmium keeps a way only if one of
# its nodes is inside the cut, so cutting exactly on the boundary loses roads
# and shorelines that cross a corner. extract-features.py then trims every
# geometry to the exact polygon.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OSM_SRC="${ROOT}/data/osm/sri-lanka-latest.osm.pbf"
REGION="${ROOT}/data/region/playable-area.geojson"
OUT="${ROOT}/data/region/clipped.osm.pbf"

command -v osmium >/dev/null || { echo "error: osmium is required (brew install osmium-tool)" >&2; exit 1; }
[[ -f "${OSM_SRC}" ]] || { echo "error: run scripts/download-osm.sh first" >&2; exit 1; }
[[ -f "${REGION}" ]] || { echo "error: draw the region with tools/region-select first" >&2; exit 1; }

TMP="$(mktemp -d)"
trap 'rm -rf "${TMP}"' EXIT

python3 - "${REGION}" "${TMP}/cut.geojson" <<'PY'
import json, sys
from shapely.geometry import mapping, shape
region = shape(json.load(open(sys.argv[1]))["geometry"])
cut = region.buffer(0.006).simplify(0.0005)
json.dump({"type": "Feature", "properties": {}, "geometry": mapping(cut)}, open(sys.argv[2], "w"))
PY

osmium extract --strategy=smart -S types=multipolygon,boundary \
  --polygon="${TMP}/cut.geojson" --output="${OUT}" --overwrite "${OSM_SRC}"
ls -lh "${OUT}"

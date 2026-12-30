#!/usr/bin/env bash
# Download the Geofabrik Sri Lanka OpenStreetMap extract.
# Idempotent: skips the download if the file already exists.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="${ROOT}/data/osm"
URL="https://download.geofabrik.de/asia/sri-lanka-latest.osm.pbf"
OUT="${DATA_DIR}/sri-lanka-latest.osm.pbf"

mkdir -p "${DATA_DIR}"

if [[ -f "${OUT}" ]]; then
  echo "Already present: ${OUT}"
  ls -lh "${OUT}"
  exit 0
fi

echo "Downloading ${URL}"
echo "This is a large file (hundreds of MB) — first run will take a while."

if command -v curl >/dev/null 2>&1; then
  curl -L --fail --progress-bar -o "${OUT}" "${URL}"
elif command -v wget >/dev/null 2>&1; then
  wget -O "${OUT}" "${URL}"
else
  echo "error: need curl or wget to download the extract" >&2
  exit 1
fi

echo "Saved to ${OUT}"
ls -lh "${OUT}"

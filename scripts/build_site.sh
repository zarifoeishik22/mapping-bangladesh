#!/usr/bin/env bash
# Build the seamless national web map into $SITE (default /tmp/site).
# Needs: data/shp (unzipped shapefiles), tippecanoe, the geoBoundaries ADM3 reference for fallbacks.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
WORK=${WORK:-/tmp/national}; SITE=${SITE:-/tmp/site}; FONTS=${FONTS:-/tmp/fonts}; MLIB=${MLIB:-/tmp/maplibre}
mkdir -p "$WORK/geojson"
python3 "$REPO/scripts/build_outlines.py" "$REPO/data/shp" "$WORK"
python3 "$REPO/scripts/build_partition.py" "$WORK"
python3 "$REPO/scripts/build_national.py" "$REPO/data/shp" "$WORK"
rm -rf "$SITE/tiles"; mkdir -p "$SITE/lib"
${TIPPECANOE:-tippecanoe} -q -P -e "$SITE/tiles" -Z0 -z13 -r1 --no-tile-compression --drop-densest-as-needed --coalesce-densest-as-needed \
  --detect-shared-borders --hilbert -f "$WORK"/geojson/*.geojsonl
cp "$REPO/web/index.html" "$WORK/places.json" "$SITE/"
mkdir -p "$SITE/dhamrai"; cp -r "$REPO/web/dhamrai/index.html" "$REPO/web/dhamrai/map.json" "$REPO/web/dhamrai/fonts" "$SITE/dhamrai/"   # upazila page
cp "$MLIB/maplibre-gl.js" "$MLIB/maplibre-gl.css" "$SITE/lib/"
cp -r "$FONTS" "$SITE/fonts"; touch "$SITE/.nojekyll"
du -sh "$SITE"; find "$SITE/tiles" -name '*.pbf' | wc -l

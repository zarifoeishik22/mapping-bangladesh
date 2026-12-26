#!/usr/bin/env bash
# Build the whole web map into $SITE (default /tmp/site).
# Needs: PDFS (folder of LGED upazila GeoPDFs), data/shp (unzipped shapefiles), tippecanoe, MapLibre GL in $MLIB,
# the geoBoundaries ADM3 reference for fallback outlines, and: pip install pymupdf shapely geopandas pyproj pandas opencv-python-headless
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
WORK=${WORK:-/tmp/national}; SITE=${SITE:-/tmp/site}; MLIB=${MLIB:-/tmp/maplibre}
mkdir -p "$WORK" "$SITE/lib" "$SITE/upazila" "$SITE/dhamrai"
python3 "$REPO/scripts/build_outlines.py" "$REPO/data/shp" "$WORK"
python3 "$REPO/scripts/build_partition.py" "$WORK"
python3 "$REPO/scripts/build_upazilas.py" "${PDFS:?set PDFS to the folder of LGED PDFs}" "$WORK/partition.pkl" "$WORK/upazila"
python3 "$REPO/scripts/build_tiles.py" "$WORK/upazila" "$WORK/partition.pkl" "$SITE"
cp "$REPO/web/index.html" "$SITE/"
cp "$REPO/web/upazila/index.html" "$SITE/upazila/"; cp "$REPO/web/dhamrai/index.html" "$SITE/dhamrai/"   # old addresses
rm -rf "$SITE/fonts"; cp -r "$REPO/web/fonts" "$SITE/fonts"
cp "$MLIB/maplibre-gl.js" "$MLIB/maplibre-gl.css" "$SITE/lib/"
touch "$SITE/.nojekyll"
du -sh "$SITE"

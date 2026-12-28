#!/usr/bin/env bash
# Build the whole web map into $SITE (default /tmp/site).
# Needs: PDFS (folder of LGED upazila GeoPDFs), data/shp (unzipped shapefiles), tippecanoe, and in $MLIB: MapLibre GL 4.7.1,
# clipper-lib 6.4.2 (clipper.js) and @supabase/supabase-js (dist/umd/supabase.js),
# the geoBoundaries ADM3 reference for fallback outlines, and: pip install pymupdf shapely geopandas pyproj pandas opencv-python-headless scipy rasterio osmium urllib3
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
WORK=${WORK:-/tmp/national}; SITE=${SITE:-/tmp/site}; MLIB=${MLIB:-/tmp/maplibre}
mkdir -p "$WORK" "$SITE/lib" "$SITE/upazila" "$SITE/dhamrai" "$SITE/make"
python3 "$REPO/scripts/build_outlines.py" "$REPO/data/shp" "$WORK"
python3 "$REPO/scripts/build_partition.py" "$WORK"
python3 "$REPO/scripts/build_upazilas.py" "${PDFS:?set PDFS to the folder of LGED PDFs}" "$WORK/partition.pkl" "$WORK/upazila"
python3 "$REPO/scripts/build_unions.py" "$WORK/upazila" "$WORK/partition.pkl" "$WORK/unions.gpkg"
A="$WORK/aligned"          # refit the correction only when the sheets or their georeferencing change: align.py fit
python3 "$REPO/scripts/align.py" apply "$WORK/upazila" "$WORK/partition.pkl" "$WORK/unions.gpkg" "${ADM3:?geoBoundaries BGD ADM3 geojson}" "${ADM2:?geoBoundaries BGD ADM2 geojson}" "$REPO/scripts/align_field.json" "$A"
[ -f "$WORK/osm_admin.pkl" ] || python3 "$REPO/scripts/fetch_osm_borders.py" "$WORK/osm_admin.pkl"        # the reference for borders
python3 "$REPO/scripts/build_areas.py" "$A/upazila" "$A/partition.pkl" "$A/unions.gpkg" "$A/adm3.geojson" "$A/adm2.geojson" "$WORK/osm_admin.pkl" "$A" "$SITE"
python3 "$REPO/scripts/build_tiles.py" "$A/upazila" "$A/partition.pkl" "$A/areas.pkl" "${OSM:?folder of the Geofabrik free shapefile extract}" "$SITE"
python3 "$REPO/scripts/build_buildings.py" "$OSM" "$WORK/osm_admin.pkl" "$SITE"
python3 "$REPO/scripts/check_key.py" "$REPO/web/config.js"        # stops here if a secret key was pasted in
cp "$REPO/web/index.html" "$REPO/web/config.js" "$SITE/"; cp "$REPO/web/make/index.html" "$SITE/make/"
rm -rf "$SITE/app"; cp -r "$REPO/web/app" "$SITE/app"
cp "$REPO/web/upazila/index.html" "$SITE/upazila/"; cp "$REPO/web/dhamrai/index.html" "$SITE/dhamrai/"   # old addresses
rm -rf "$SITE/fonts"; cp -r "$REPO/web/fonts" "$SITE/fonts"
cp "$MLIB/maplibre-gl.js" "$MLIB/maplibre-gl.css" "$MLIB/clipper.js" "$MLIB/supabase.js" "$SITE/lib/"
touch "$SITE/.nojekyll"
du -sh "$SITE"

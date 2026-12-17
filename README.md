# mapping-bangladesh

LGED upazila maps of Bangladesh, digitised from the official GeoPDFs into ArcGIS-ready shapefiles
(vector lines, polygons and points, **WGS 84 / EPSG:4326**) - 474 upazilas, 8 divisions, no tracing by hand.
Built so a web map-maker can turn layers on/off and export clean maps.

**Live viewer:** https://zarifoeishik22.github.io/mapping-bangladesh/ - pick a district and upazila,
toggle layers, export the view as SVG (layered, Illustrator-ready) or PNG.

## Get the data

`data/shapefiles/<DIVISION>.zip` - one zip per division, 11 layers each. Unzip and add to ArcGIS / QGIS.

| layer | geometry | what | records (all divisions) |
|---|---|---|---|
| `lged_roads` | line | national / regional / zila / upazila / union / village A / village B, pucca or katcha | 194,557 |
| `lged_boundaries` | line | union, municipal, upazila, district, division, international (`btype`) | 88,297 |
| `lged_rivers` | line | rivers, khals, canals | 57,173 |
| `lged_rivers_wide` | polygon | wide rivers with sand | 1,772 |
| `lged_waterbodies` | polygon | haors, beels, ponds | 7,750 |
| `lged_chars` | polygon | river sandbars | 1,027 |
| `lged_settlements` | polygon | built-up areas | 247,119 |
| `lged_railways`, `lged_embankments` | line | | 1,715 / 2,572 |
| `lged_points` | point | schools, mosques, markets, HQs, clinics, post offices ... (`fclass`, `name`) | 126,698 |
| `lged_labels` | point | `road_id` (87,228), `place` names, `neighbour` names | 116,228 |

Every record carries `division`, `district`, `upazila` and `src` (source map).
Field values: see `docs/METHOD.md` (section 4).

## How good is it?

- Neighbouring maps' shared borders agree to a **median 2.0 m** (95 % within 3.3 m).
- Against an independent open boundary set: median **135 m** (84 % of maps within 250 m).
  39 maps (hill tracts, coastal chars) differ by 0.4-2 km and are flagged in `data/qa_maps.csv`.
- Georeferencing error from the PDFs themselves: <= 0.54 m.

## What is not there yet

| gap | scale | note |
|---|---|---|
| District-level maps (raster scans) | 70 PDFs | need raster tracing + control points |
| Settlements missing (rasterised by LGED) | 83 maps | flag in `qa_maps.csv` |
| Roads missing | Dhobaura | raster strips |
| Forest / hill patterns | all | symbol fills, no boundaries |
| Mouza level | - | out of scope |

Please read **METHOD.md section 6** before relying on: national/regional/zila road split, and the health-symbol
legend swap.

## Rebuild

```
python scripts/lged_crawl.py inventory.json && python scripts/lged_download.py inventory.json <pdf_root>   # ~1 GB of PDFs, ~25 min
python scripts/survey_pdfs.py  <pdf_root> survey.json
python scripts/batch_extract.py <pdf_root> <work>/outall        # ~3 min on 4 cores
python scripts/assemble_dataset.py <work>/outall <pdf_root> data/shp
python scripts/validate_vs_reference.py data/shp <geoBoundaries ADM3.geojson> ref_check.csv
python scripts/validate_neighbours.py   data/shp nb_check.csv
python scripts/add_qa_metrics.py data/qa_maps.csv ref_check.csv nb_check.csv
```
Needs `pymupdf shapely pyproj geopandas pyogrio numpy pandas`.

## Licence note

Source maps are (c) Local Government Engineering Department, Bangladesh. Confirm redistribution terms with LGED
before making the data public. The open reference used for validation is not included.

## Web viewer

- Source: `web/index.html` (no build step, no external libraries, no basemap).
- Data: `scripts/export_web.py` turns `data/shp/` into one compact JSON per district
  (coordinates in 1e-5 deg, delta-encoded; lines simplified to ~5 m, settlements to ~25 m and >= 6,000 m2).
  The shapefiles remain the full-resolution product.
- Hosting: GitHub Pages from the `gh-pages` branch, which holds only the built site.

Rebuild and redeploy:

```bash
python3 scripts/export_web.py data/shp /tmp/site      # ~5 min, writes index.json + d/*.json
cp web/index.html /tmp/site/ && touch /tmp/site/.nojekyll
cd /tmp/site && git init -b gh-pages && git add -A && git commit -m "Rebuild site" \
  && git push -f https://github.com/zarifoeishik22/mapping-bangladesh gh-pages
```

Coverage: 63 of 64 districts. Rajshahi district has no folder on the LGED server.

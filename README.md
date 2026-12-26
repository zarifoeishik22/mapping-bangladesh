# mapping-bangladesh

LGED upazila maps of Bangladesh, digitised from the official GeoPDFs into ArcGIS-ready shapefiles
(vector lines, polygons and points, **WGS 84 / EPSG:4326**) - 474 upazilas, 8 divisions, no tracing by hand.
Built so a web map-maker can turn layers on/off and export clean maps.

**Live map:** https://zarifoeishik22.github.io/mapping-bangladesh/ - one map of Bangladesh stitched from all LGED
upazila maps. Zoom in to any upazila for its full detail; search by upazila, district or division; toggle layers.
What is missing: [`docs/MISSING.md`](docs/MISSING.md).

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

## Web map

One page, `web/index.html` (MapLibre GL, own style, Anek Latin type under SIL OFL, no outside servers).
`scripts/build_site.sh` builds the whole site:

1. `build_outlines.py` - one outline per upazila map from its own boundary lines (421 of 474 maps).
2. `build_partition.py` - make the outlines tile the country with no overlaps. Maps whose outline will not close
   (coast, hill tracts; 52) use the geoBoundaries ADM3 outline (CC BY 4.0). Areas no map covers are "no data".
3. `build_upazilas.py` - one compact data file per sheet, straight from its GeoPDF. Where a sheet keeps wide rivers,
   settlements, sandbars, forest or hills as a picture, they are traced from it.
4. `build_tiles.py` - trim each sheet to its own territory, draw upazila, district and division outlines once, hatch
   large areas where a sheet draws nothing, and make vector tiles z4-13 with tippecanoe. Zoom levels are applied by a
   filter because tippecanoe 2.49 keeps one feature per tile when features carry their own minzoom.

`?u=division/district/upazila` opens the map on that upazila; the older `/upazila/` and `/dhamrai/` addresses redirect.
The upazila name in the panel follows the middle of the view. Hatched areas have no LGED map (see `docs/MISSING.md`:
16 rural upazilas and 46 city thanas) or nothing drawn on the sheet (southern Sundarbans).

Hosting: GitHub Pages from the `gh-pages` branch, which holds only the built site (about 170 MB of tiles).
Source PDFs: the `lged-pdfs` branch (1,091 files, 615 MB).

`build_upazila_vector.py` + `build_upazila_page.py` are the earlier route that keeps LGED's own colours and line
styles exactly, as SVG (about 2.5 min per sheet).


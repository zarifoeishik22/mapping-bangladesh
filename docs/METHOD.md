# How the LGED maps were digitised

Source: 1,091 PDFs downloaded from the LGED map archive (`oldweb.lged.gov.bd/UploadedDocument/Map/`), 1,013 unique.
This document records *how* each number in the shapefiles was derived, and what evidence supports each assumption,
so that every choice can be checked or reversed.

## 1. The PDFs are vector GeoPDFs, not scans

93 % (1,019) of the PDFs are ArcMap 10.3–10.7 exports ("GeoPDF"): every line is a real vector path tagged with the ArcMap
layer it came from, and the map frame is tied to lat/long corners (`/VP` viewport + `/GPTS`). Nothing was traced by hand.
The 70 district-level PDFs + 2 others are **single raster images** (no vectors, no text): not digitised yet.

## 2. Georeferencing

For each map: page frame (BBox) -> four lat/long corners -> projected through the CRS stored in the PDF (Bangladesh
Lambert Conformal Conic, Everest 1937 ellipsoid) -> a scale+translate fit (rotation is zero in LCC).

| check | result |
|---|---|
| fit residual at the four corners | median 0.32 m, max 0.54 m (1,019 maps) |
| scale vs printed "R.F. 1:75,000" (Monohardi) | 26.47 m/pt computed vs 26.46 m/pt expected |
| frame is axis-aligned and north-up in projected space | yes, all maps |

## 3. Datum (the assumption that matters most)

The maps state one of three datums (of the 474 base maps: Everest-Bangladesh 269 maps, Everest-Adj-1937 78, **WGS84 127**). The WGS84 label is
**cosmetic**: the LGED data are on the Everest 1937 / Gulshan 303 datum in all three groups. Test (boundaries vs open
geoBoundaries ADM3, same maps under two hypotheses):

| hypothesis | typical median offset | east-west bias |
|---|---|---|
| use coordinates as labelled | 200-280 m | 100-150 m west |
| **treat as Gulshan 303 (EPSG:4682) -> WGS84** | **80-145 m** | **~0 (+-30 m)** |

Held for maps labelled WGS84 too. All output is therefore transformed EPSG:4682 -> EPSG:4326 (PROJ: Helmert
dX 283.729, dY 735.942, dZ 261.143 m). If you prefer a different Bangladesh transformation, re-run with another pipeline
in `Georef.to_wgs84()`.

**A smooth drift remains.** Compared with OpenStreetMap's roads (traced from satellite pictures) the sheets sit about 75 m
too far east in Khulna, 65 m too far north in Dhaka, 185 m too far south in Rangpur and 280 m in Panchagarh. It changes smoothly over the country, as an
imperfect datum shift does. `align.py` fits one nationwide correction (a fourth-degree polynomial, robust against odd
sheets) and applies it to everything drawn from LGED on the website, so neighbouring sheets still meet:

| LGED main roads, half of them kept out of the fit | before | after |
|---|---|---|
| typical distance to the nearest OpenStreetMap street | 82 m | 52 m |
| within 40 m | 27 % | 44 % |

What is left is each sheet's own drawing error. `data/shapefiles` is not corrected; the geodatabase from `build_gis.py` is.

## 4. Classifying features (styles decoded from the maps' own legends)

A survey of 73 maps found only 49 distinct line/fill styles and ~28 symbol glyphs, so classification is rule-based and
deterministic. Rules live in `scripts/extract_map.py`.

**Roads** (colour + width; dashes were exported as thousands of 2 pt segments and are stitched back into lines)

| style | class |
|---|---|
| black 3.12 / 1.92 / 1.44 pt (layer `rdl*`) | national / regional / zila *(by width order; see caveats)* |
| red 1.44, orange 1.44 | upazila pucca, katcha |
| blue 1.2, green 1.2 | union pucca, katcha |
| purple dashed, red dashed | village A pucca, katcha |
| dark-blue dashed, green dashed | village B pucca, katcha |

**Admin boundaries**: geometry from the continuous pale-yellow band under each boundary; type from the black dash
pattern on top. Width 0.72 = union, 0.48 = municipal; at width 1.2 the dash *rhythm* separates levels: **2 dots between
dashes = upazila, 3 = district, 4 = division** (verified on Monohardi: edges bordering Kishoreganj/Gazipur read
"district", edges bordering Shibpur/Belabo in the same district read "upazila"). International borders carry hazard-glyph
markers. Very short connector arcs inherit the type of touching arcs (`basis = inherited`).

**Points**: ESRI marker-font glyph combinations (`fclass`). Symbols are placed at the glyph's true centre using measured
font metrics (0.34 em assumed for the non-embedded `ESRIGeometricSymbols`; about +-20 m at 1:100,000).

**Names**: HQ / market / growth-centre symbols take the nearest English label (`name`, `name_d` = distance in map points,
1 pt = 26-53 m depending on scale). The upazila HQ takes the blue upazila-name label. Best-effort: filter on `name_d`.

**Road IDs**: numeric labels from the `*_road.pdf` maps, stored as points (`lged_labels`, `kind = road_id`, `angle`),
not yet snapped to road lines.

## 5. Validation

| test | result |
|---|---|
| **Internal**: gap between a map's borders and its neighbours' borders (472 maps) | median **2.0 m**, 95th pct 3.3 m |
| **External**: median distance of boundaries to open reference | median **135 m**; 60 % of maps < 150 m, 84 % < 250 m |
| Maps > 400 m from reference | 39 (flagged in `data/qa_maps.csv`) |

The 39 outliers: southern Bandarban/Khagrachari/Rangamati (1.3-2.1 km) and Barisal/Noakhali coast and chars (0.4-0.8 km).
For the hill maps the internal check shows they agree with their neighbours to ~3 m, and a neighbour (Lama) matches the
reference to 56 m, so this is a **boundary-definition difference**, not a registration error (a translation error would
break the shared borders). Coastal/river-char boundaries move with the rivers. They are flagged, not corrected.

## 6. Known limitations

1. **83 maps have no vector settlements** and **Dhobaura has no vector roads**: those layers were exported as raster
   strips by LGED (`flags` in `qa_maps.csv`). Forest/hill pattern fills are not extracted (tens of thousands of tiny tree
   icons, no boundaries).
2. **Road classes national/regional/zila** are inferred from line width ordering and the legend; confirm with a map
   where you know a national highway.
3. **Health symbols**: the maps' legend labels the red cross "Upazila Health Complex" and the beige square "Community
   Clinic". Counts say the opposite (about 20 red crosses and 1 beige square per upazila; the layer is literally named
   "Community Clinic"), so red cross = `community_clinic`, beige square = `upazila_health_complex`. `note` records this.
4. Boundary type is unresolved for 1,119 arcs (`unknown`) and 5,344 (`upazila_or_higher`) - mostly tiny arcs.
5. Upazila overview maps only. Mouza-level and the 70 raster district maps are out of scope for this release.
6. LGED's own positional accuracy (1994-95 base maps, Landsat 1998, field check 2016) bounds everything above.

## 7. LGED and OpenStreetMap in one map

One switch per feature; nothing is drawn twice. The weaker copy of a feature is left out. Measured over the whole country,
on land LGED covers:

| feature | LGED | OpenStreetMap | drawn |
|---|---|---|---|
| Roads | 268,934 km, with class and pucca / katcha | 215,303 km | LGED, plus town streets (47 towns) and 23 km of highway the sheets lack |
| Railway | 2,431 km | 3,839 km | OpenStreetMap |
| Settlement | 13,731 sq km | 850 sq km | LGED |
| Forest | 13,692 sq km | 5,933 sq km | LGED |
| Rivers and khals | 53,856 km + wide rivers | 54,918 km | LGED |
| Schools and madrasas | 76,299 | 8,600 | LGED |
| Clinics, mosques, markets | 9,562 / 14,548 / 15,998 | 900 / 12,000 / 3,700 | LGED |
| Ponds, parks, metro, hospitals, universities, stations, ferry ghats, temples, churches, banks, road and river names | none | yes | OpenStreetMap |

A town street is kept when less than half of it lies within 45 m of an LGED road. On land no sheet covers (16 upazilas,
46 city thanas, the southern Sundarbans) OpenStreetMap fills every feature under the same name: trunk = national highway,
primary = regional highway, secondary = zila road, tertiary = upazila road.
In the southern Sundarbans it has no shape for the tidal rivers, only a mangrove shape that leaves them open; those openings
are drawn as wide rivers.

Buildings come from OpenStreetMap alone (LGED has none). They are as complete as its mappers made them: dense in towns
and in areas mapped for flood and cyclone work, thinner elsewhere. A typical upazila has 33 per square km; Savar has 919,
Paikgacha 3.6, and 49 upazilas fewer than one. An empty patch means "not drawn yet", not "no houses". For lived-in land use the
settlement layer, which comes from LGED.

## 8. Borders

OpenStreetMap is the reference: it supplies the border with India and Myanmar (4,108 km) and the outline of every upazila it
has. Its country, 8 divisions and 64 districts are complete. Its 475 upazilas are an older set: about 40 newer upazilas and
the city thanas are lumped into their former parents. LGED's line divides those inside OpenStreetMap's outline, and
geoBoundaries' line divides the city thanas.

It is not always the better line. Checked against a third source, the UN / BBS boundaries (OCHA common operational dataset),
used only for checking and not part of the map:

| inner upazila borders | typical distance to UN / BBS | 90 % within |
|---|---|---|
| LGED | 131 m | 650 m |
| OpenStreetMap | 162 m | 780 m |
| this map | 142 m | 524 m |

Where the two disagree by less than about 200 m, UN / BBS sides with either equally often. Where they disagree by more than
600 m it sides with LGED about three times in four; in the three Hill Tracts districts OpenStreetMap is 1-2 km off. Following
it everywhere would move 68 unions out of the upazila LGED puts them in. So LGED's line stays in 404 patches (`scripts/osm_off.json`), where
UN / BBS agrees with LGED and OpenStreetMap's line is mostly over 1 km away, or mostly over 600 m away and would take a
quarter or more of a union. Result: 57 % of the inner border length lies on OpenStreetMap's line, 40 % on LGED's, 3 % on
neither (between city thanas, and halfway across channels). Against UN / BBS the largest errors are smaller than on LGED's maps
and the typical one is slightly larger.

Unions are cut or stretched to the corrected outline of their upazila. Four moved to the neighbouring upazila. OpenStreetMap's
areas run 22 km out to sea; here they end at the coast, but take in the channels between the islands (up to 15 km wide), so a
border runs through a channel once instead of around every sandbar. Coastal upazilas such as Sandwip and Monpura therefore
cover much more than their land: do not use these outlines to measure land area. To follow OpenStreetMap everywhere, empty `osm_off.json` to `[]`
and rebuild.

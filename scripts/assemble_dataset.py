"""
assemble_dataset.py - merge per-map extraction output into deduplicated, ArcGIS-ready shapefiles.

usage: assemble_dataset.py <extract_dir> <pdf_root> <out_dir>

* drops byte-identical duplicate PDFs (Mymensingh division maps are filed under DHAKA *and* MYMENSINGH);
* per upazila, the *general* map is the base for every layer, the *_road* map only supplies road-ID labels
  (the road maps omit settlement polygons);
* writes <out_dir>/<DIVISION>/lged_<layer>.shp  (EPSG:4326, UTF-8) and <out_dir>/../qa_maps.csv
"""
import sys, os, re, json, pickle, hashlib, collections, csv
import shapely
import geopandas as gpd
import pandas as pd

EX, PDFROOT, OUT = sys.argv[1:4]
qa = [m for m in json.load(open(os.path.join(EX, "qa.json"))) if m["ok"]]

# ---- duplicates (identical bytes)
h = collections.defaultdict(list)
for m in qa:
    h[hashlib.md5(open(os.path.join(PDFROOT, m["src"]), "rb").read()).hexdigest()].append(m["src"])
drop = set()
for grp in h.values():
    if len(grp) > 1:
        keep = next((g for g in sorted(grp) if g.startswith("MYMENSINGH/")), sorted(grp)[0])
        drop |= set(grp) - {keep}
qa = [m for m in qa if m["src"] not in drop]

# ---- choose base (general) and road map per upazila
units = collections.defaultdict(dict)
for m in qa:
    units[(m["district"].lower(), m["upazila"].lower())][m["map_type"]] = m
use_base, use_road = {}, {}
for key, d in units.items():
    base = d.get("general") or d.get("road")
    use_base[base["src"]] = base
    if d.get("road") and d.get("general"):
        use_road[d["road"]["src"]] = d["road"]

BASE_CLASSES = ["roads", "boundaries", "rivers", "rivers_wide", "waterbodies", "chars", "settlements", "railways", "embankments", "points", "labels"]
rows = collections.defaultdict(list)
for cls in BASE_CLASSES:
    p = os.path.join(EX, cls + ".pkl")
    if not os.path.exists(p):
        continue
    for wkb, a in pickle.load(open(p, "rb")):
        s = a["src"]
        if s in use_base:
            if cls == "labels" and a.get("kind") == "road_id":
                continue  # road IDs come from the road map
            rows[cls].append((wkb, a))
        elif s in use_road and cls == "labels" and a.get("kind") == "road_id":
            rows[cls].append((wkb, a))

RENAME = {"layer": "lyr_name"}
KEEP = {
    "roads": ["rclass", "surface"],
    "boundaries": ["btype", "basis"],
    "rivers": [], "rivers_wide": [], "waterbodies": [], "chars": [], "settlements": [], "railways": [], "embankments": [],
    "points": ["fclass", "name", "name_d", "note"],
    "labels": ["text", "size", "angle", "kind"],
}
ID = ["division", "district", "upazila", "src"]
os.makedirs(OUT, exist_ok=True)
summary = {}
for cls, lst in rows.items():
    recs = []
    for wkb, a in lst:
        if cls == "labels":
            t = (a.get("text") or "").strip()
            if a.get("kind") == "place" and (re.fullmatch(r"(SCALE|LEGEND|R\.F\.?.*|[0-9.,:\s]+|N|S|E|W)", t, re.I) or len(t) < 2):
                continue  # map furniture (scale bar, scale text, north arrow, tick numbers); road IDs are kept
            if a.get("kind") == "place" and re.match(r"(UPAZILA|DISTRICT|DIVISION|THANA)\b", t, re.I):
                a = dict(a, kind="neighbour")
        r = {k: a.get(k) for k in KEEP[cls]}
        r.update({k: a[k] for k in ID})
        r["lyr_name"] = a.get("layer", "")
        r["geometry"] = shapely.from_wkb(wkb)
        recs.append(r)
    gdf = gpd.GeoDataFrame(recs, geometry="geometry", crs="EPSG:4326")
    gdf["src"] = gdf["src"].str.replace(".pdf", "", regex=False)
    gdf = gdf[~gdf.geometry.is_empty & gdf.geometry.notna()]
    want = {"roads": "LineString", "boundaries": "LineString", "rivers": "LineString", "railways": "LineString",
            "embankments": "LineString", "points": "Point", "labels": "Point"}.get(cls, "Polygon")
    gdf = gdf[gdf.geometry.geom_type == want]
    # use the unique division-of-record: MYMENSINGH-division files already carry it in their path
    for div, g in gdf.groupby("division"):
        d = os.path.join(OUT, div)
        os.makedirs(d, exist_ok=True)
        g.drop(columns=[]).to_file(os.path.join(d, "lged_%s.shp" % cls), driver="ESRI Shapefile", encoding="UTF-8")
    summary[cls] = len(gdf)
    print(cls, len(gdf), flush=True)

# ---- per-map QA table
qrows = []
for m in qa:
    role = "base" if m["src"] in use_base else "road-ids only" if m["src"] in use_road else "duplicate/unused"
    c = m["counts"]
    flags = []
    if m["map_type"] == "general":
        if c.get("roads", 0) == 0:
            flags.append("no vector roads (raster body)")
        if c.get("settlements", 0) == 0:
            flags.append("no vector settlements (rasterised)")
    qrows.append(dict(src=m["src"], division=m["division"], district=m["district"], upazila=m["upazila"], map_type=m["map_type"], role=role,
                      scale_1_to=m["scale_1_to"], datum_label=m["datum_label"], georef_resid_m=m["resid_m"],
                      **{"n_" + k: v for k, v in sorted(c.items())}, flags="; ".join(flags)))
pd.DataFrame(qrows).to_csv(os.path.join(os.path.dirname(OUT.rstrip("/")), "qa_maps.csv"), index=False)
json.dump(dict(dropped_duplicates=sorted(drop), layers=summary, base_maps=len(use_base), road_maps=len(use_road)),
          open(os.path.join(os.path.dirname(OUT.rstrip("/")), "build_summary.json"), "w"), indent=1)
print("base maps:", len(use_base), "| road-id maps:", len(use_road), "| dropped duplicates:", len(drop))

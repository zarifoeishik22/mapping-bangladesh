"""Absolute-accuracy check: distance from every upazila map's boundary lines (as written to the shapefiles)
to an independent open reference (geoBoundaries BGD ADM3; fetch from
https://media.githubusercontent.com/media/wmgeolab/geoBoundaries/main/releaseData/gbOpen/BGD/ADM3/geoBoundaries-BGD-ADM3_simplified.geojson).
The reference is used for checking only and is not redistributed.
usage: validate_vs_reference.py <shp_dir> <reference.geojson> <out.csv>"""
import sys, glob, numpy as np, geopandas as gpd, shapely, pandas as pd
from shapely import STRtree
shp, refp, out = sys.argv[1:4]
ref = gpd.read_file(refp).to_crs(32646)
parts = np.array(list(shapely.get_parts(shapely.union_all([g.boundary for g in ref.geometry]))), dtype=object)
tree = STRtree(list(parts))
gdf = pd.concat([gpd.read_file(f, columns=["btype", "src"]) for f in glob.glob(shp + "/*/lged_boundaries.shp")])
gdf = gdf[gdf.btype.isin(["upazila", "district", "division", "upazila_or_higher"])].to_crs(32646)
rows = []
for src, g in gdf.groupby("src"):
    pts = []
    for ln in g.geometry:
        n = max(2, min(12, int(ln.length // 150) + 1))
        pts += [ln.interpolate(t, normalized=True) for t in np.linspace(0, 1, n)]
    if len(pts) < 15:
        continue
    P = shapely.points(np.array([[p.x, p.y] for p in pts]))
    idx = tree.nearest(P)
    d = shapely.distance(P, parts[idx])
    rows.append((src, len(pts), float(np.median(d)), float(np.percentile(d, 75))))
pd.DataFrame(rows, columns=["src", "n_points", "median_m", "p75_m"]).to_csv(out, index=False)
print("maps checked:", len(rows))

"""Internal-consistency check: gap between a map's boundary lines and the boundary lines of neighbouring maps
(shared borders should coincide).  usage: validate_neighbours.py <shp_dir> <out.csv>"""
import sys, glob, numpy as np, geopandas as gpd, shapely, pandas as pd
from shapely import STRtree
shp, out = sys.argv[1:3]
g = pd.concat([gpd.read_file(f, columns=["btype", "src"]) for f in glob.glob(shp + "/*/lged_boundaries.shp")])
g = g[g.btype.isin(["upazila", "district", "division", "upazila_or_higher"])].to_crs(32646).reset_index(drop=True)
lines, srcs = g.geometry.values, g.src.values
tree = STRtree(lines)
res = []
for src, idx in g.groupby("src").groups.items():
    pts = []
    for i in idx:
        ln = lines[i]
        n = max(2, min(10, int(ln.length // 150) + 1))
        pts += [ln.interpolate(t, normalized=True) for t in np.linspace(0, 1, n)]
    if len(pts) < 20:
        continue
    P = shapely.points(np.array([[p.x, p.y] for p in pts]))
    dm = np.full(len(P), np.inf)
    for k, p in enumerate(P):
        for c in tree.query(p.buffer(3000)):
            if srcs[c] != src:
                dm[k] = min(dm[k], p.distance(lines[c]))
    ok = dm < 3000
    if ok.sum() >= 8:
        res.append((src, int(ok.sum()), float(np.percentile(dm[ok], 10)), float(np.median(dm[ok]))))
pd.DataFrame(res, columns=["src", "n_near", "p10_m", "median_gap_m"]).to_csv(out, index=False)
print("maps with neighbours:", len(res))

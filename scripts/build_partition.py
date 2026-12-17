"""Step 1b: turn per-map outlines into a seamless, non-overlapping partition of Bangladesh.
- accepted: outline closed from the map's own boundary arcs
- fallback: reference ADM3 polygon (geoBoundaries, CC BY) containing the map's HQ, widened 1.5 km into
  unclaimed space (sea, unmapped areas), minus every accepted outline
Leftover slivers are merged into the neighbour sharing the longest edge."""
import pickle, sys, numpy as np, geopandas as gpd, pandas as pd
from shapely.ops import unary_union
from shapely.geometry import Point
OUT = sys.argv[1]
g = pickle.load(open(f'{OUT}/outlines.pkl','rb'))
REF = gpd.read_file('/home/user/lged_work/ref/gb_adm3.geojson').to_crs(32646)
OUTDATED_REF = {'Karnaphuli','Lalmai','Osmaninagar','balaganj','comilla-s daksin'}   # reference predates these splits
P = pickle.load(open(f'{OUT}/seeds.pkl','rb')) if False else None

def acceptable(r):
    if r.geometry is None: return False
    if r.upazila in OUTDATED_REF: return True
    return 0.55 <= r.area_ratio <= 3.0
g['accepted'] = g.apply(acceptable, axis=1)
g['method'] = np.where(g.accepted, 'own boundary', 'reference fallback')

import time; T=time.time()
from shapely import make_valid, set_precision
def mv(x):
    x = make_valid(set_precision(x, 0.01))
    if x.geom_type == 'GeometryCollection':
        x = unary_union([p for p in x.geoms if p.geom_type in ('Polygon','MultiPolygon')])
    return x

g['rank'] = g.status.map({'closed@20m':0,'closed@60m':1,'closed@150m':2}).fillna(9)
def resolve(order, geoms):
    """each polygon loses the parts already taken by earlier (higher-priority) intersecting polygons"""
    done = []; tree_geoms = []
    from shapely.strtree import STRtree
    out = {}
    prior = gpd.GeoSeries([geoms[i] for i in order], crs=32646)
    sidx = prior.sindex
    for k, i in enumerate(order):
        hits = [j for j in sidx.query(geoms[i], predicate='intersects') if j < k]
        out[i] = mv(geoms[i].difference(unary_union([out[order[j]] for j in hits]))) if hits else geoms[i]
    return out
acc = g[g.accepted].sort_values('rank').index.tolist()
import os
CACHE = f'{OUT}/accepted_cache.pkl'
if os.path.exists(CACHE): geoms, claimed = pickle.load(open(CACHE,'rb'))
else:
    geoms = resolve(acc, {i: mv(g.geometry[i]) for i in acc})
    claimed = unary_union(list(geoms.values()))
    pickle.dump((geoms, claimed), open(CACHE,'wb'))
print('accepted resolved', round(time.time()-T), 's', flush=True)

import glob
Pts = pd.concat([gpd.read_file(f) for f in glob.glob('/home/user/mapping-bangladesh/data/shp/*/lged_points.shp')]).to_crs(32646)
seed = {}
for s_, d in Pts.groupby('src'):
    hq = d[d.fclass=='upazila_hq']
    seed[s_] = hq.geometry.iloc[0] if len(hq) else unary_union(list(d.geometry)).centroid
import difflib, re as _re
def norm(x):
    x = _re.sub(r'-s\b', ' sadar', str(x).lower())
    x = _re.sub(r'\(.*?\)', '', x)
    return _re.sub(r'[^a-z]', '', x).replace('ph','f').replace('oo','u').replace('ee','i').replace('kh','k').replace('chh','ch')
REF['n'] = REF.shapeName.map(norm)
cent = {s_: unary_union(list(d.geometry)).centroid for s_, d in Pts.groupby('src')}
fbg = {}; named = set()
for i, r in g[~g.accepted].iterrows():
    c = cent.get(r.src)
    if c is None: continue
    near = REF[REF.distance(c) < 40000]
    sc = [(difflib.SequenceMatcher(None, norm(r.upazila), n).ratio(), k) for k, n in zip(near.index, near.n)]
    best = max(sc) if sc else (0, None)
    if best[0] >= 0.75:
        poly = REF.geometry[best[1]]; named.add(i)
    else:
        sp = seed.get(r.src)
        cand = REF[REF.contains(sp)]
        if len(cand)==0: cand = REF.iloc[[REF.distance(sp).values.argmin()]]
        poly = cand.geometry.iloc[0]
    fbg[i] = mv(mv(poly.buffer(1500)).difference(claimed))
print('fallbacks matched by name', len(named), 'of', len(fbg), flush=True)
fbo = sorted(fbg, key=lambda i: (i not in named, fbg[i].area))
geoms.update(resolve(fbo, fbg))
print('fallbacks resolved', round(time.time()-T), 's', flush=True)
part = gpd.GeoDataFrame(g.drop(columns='geometry'), geometry=[geoms.get(i) for i in g.index], crs=32646)
part = part[part.geometry.notna() & ~part.geometry.is_empty]
# national extent: union of reference + our outlines; leftover = extent - partition
extent = unary_union([unary_union(list(REF.geometry)), unary_union(list(part.geometry))])
left = extent.difference(unary_union(list(part.geometry)))
pieces = [p for p in getattr(left,'geoms',[left]) if p.area>0]
part = part.reset_index(drop=True)
sidx = part.sindex
merged = 0; nodata = []; adds = {}
import shapely
pieces = [p for p in pieces if p.area > 1]
# thin seams between neighbouring outlines (median 2 m) are left alone: mean width = 2*area/perimeter
thin = [p for p in pieces if 2*p.area/p.length < 25]
pieces = [p for p in pieces if 2*p.area/p.length >= 25]
print('thin seams ignored', len(thin), 'km2', round(sum(p.area for p in thin)/1e6,1), flush=True)
print('leftover pieces', len(pieces), round(time.time()-T),'s', flush=True)
lost = g[~g.src.isin(part.src)]
lost_seeds = [(r, seed.get(r.src)) for _, r in lost.iterrows() if seed.get(r.src) is not None]
newrows = []
for p in pieces:
    if p.area >= 5e6:
        owners = [r for r, sp in lost_seeds if p.contains(sp)]
        if owners:
            r = owners[0]; row = r.drop(labels=['geometry']).to_dict(); row['geometry'] = p; row['method'] = 'unclaimed area around HQ'
            newrows.append(row); merged += 1
        else:
            nodata.append(p)
        continue
    pb = p.buffer(5)
    near = list(sidx.query(pb, predicate='intersects'))
    if not near: nodata.append(p); continue
    a, j = max((part.geometry.iloc[j].intersection(pb).area, j) for j in near)
    adds.setdefault(j, []).append(p.buffer(1)); merged += 1
for j, ps in adds.items():
    part.at[j,'geometry'] = unary_union([part.geometry.iloc[j]]+ps)
if newrows: part = pd.concat([part, gpd.GeoDataFrame(newrows, geometry='geometry', crs=32646)], ignore_index=True)
part['geometry'] = part.geometry.buffer(0)
pickle.dump((part, nodata), open(f'{OUT}/partition.pkl','wb'))
print(part.method.value_counts().to_string()); print('slivers merged', merged, 'no-data pieces', len(nodata), 'no-data km2', round(sum(p.area for p in nodata)/1e6))
ov = part.geometry.area.sum() - unary_union(list(part.geometry)).area
print('overlap km2', round(ov/1e6,3), 'total km2', round(unary_union(list(part.geometry)).area/1e6))

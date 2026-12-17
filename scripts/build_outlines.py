"""Step 1 of the seamless national build: one outline polygon per upazila map.
Join the map's upazila-or-higher boundary arcs, close gaps by buffering D m, take the enclosed face
that contains the map's upazila HQ, buffer back by D."""
import sys, glob, pickle, numpy as np, pandas as pd, geopandas as gpd
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
from multiprocessing import Pool
SHP, OUT = sys.argv[1], sys.argv[2]
UTM = 32646
UP = ['upazila','upazila_or_higher','district','division','international']

def load(layer):
    return pd.concat([gpd.read_file(f) for f in glob.glob(f'{SHP}/*/lged_{layer}.shp')]).to_crs(UTM)
B = load('boundaries'); P = load('points')
REF = gpd.read_file('/home/user/lged_work/ref/gb_adm3.geojson').to_crs(UTM)
Bg = dict(tuple(B.groupby('src'))); Pg = dict(tuple(P.groupby('src')))

def faces(lines, D):
    g = unary_union(list(lines)).buffer(D, resolution=4)
    polys = [g] if g.geom_type == 'Polygon' else list(getattr(g, 'geoms', []))
    return [Polygon(r) for p in polys for r in p.interiors]

def one(src):
    b = Bg.get(src); p = Pg.get(src)
    meta = dict(src=src, division=b.division.iloc[0] if b is not None else None,
                district=b.district.iloc[0] if b is not None else None,
                upazila=b.upazila.iloc[0] if b is not None else None)
    hq = p[p.fclass=='upazila_hq'] if p is not None else []
    seed = hq.geometry.iloc[0] if len(hq) else (unary_union(list(p.geometry)).centroid if p is not None else None)
    meta['seed'] = 'hq' if len(hq) else 'centroid'
    if b is None or seed is None: return dict(meta, status='no data', geometry=None)
    arcs = b[b.btype.isin(UP)].geometry
    for D in (20, 60, 150):
        hit = [f for f in faces(arcs, D) if f.contains(seed)]
        if hit:
            poly = min(hit, key=lambda f: f.area).buffer(D, resolution=4)
            return dict(meta, status=f'closed@{D}m', D=D, geometry=poly)
    return dict(meta, status='open', geometry=None)

if __name__ == '__main__':
    srcs = sorted(set(Bg) | set(Pg))
    with Pool() as pool: res = pool.map(one, srcs, chunksize=4)
    g = gpd.GeoDataFrame(res, geometry='geometry', crs=UTM)
    # compare with reference upazila of largest overlap
    ok = g[g.geometry.notna()].copy()
    ref_area = []
    for geom in ok.geometry:
        cand = REF[REF.intersects(geom)]
        if len(cand)==0: ref_area.append((None,np.nan)); continue
        ov = cand.geometry.intersection(geom).area
        r = cand.loc[ov.idxmax()]; ref_area.append((r.shapeName, geom.area/r.geometry.area))
    ok['ref_name'] = [a for a,_ in ref_area]; ok['area_ratio'] = [b for _,b in ref_area]
    g = g.merge(ok[['src','ref_name','area_ratio']], on='src', how='left')
    g['area_km2'] = g.geometry.area/1e6
    pickle.dump(g, open(f'{OUT}/outlines.pkl','wb'))
    print(g.status.value_counts().to_string())
    print('area ratio quantiles', g.area_ratio.quantile([.05,.25,.5,.75,.95]).round(2).to_dict())
    print('ratio outside 0.75-1.33:', ((g.area_ratio<0.75)|(g.area_ratio>1.33)).sum())

"""Step 2: clip every map's features to its own partition polygon and write tile-ready GeoJSONSeq.
Each feature carries a tippecanoe minzoom so detail appears progressively."""
import sys, glob, json, pickle, re, os
import numpy as np, geopandas as gpd, pandas as pd, shapely
from shapely.ops import unary_union
from multiprocessing import Pool
SHP, OUT = sys.argv[1], sys.argv[2]
part, nodata = pickle.load(open(f'{OUT}/partition.pkl','rb'))
part['geometry'] = part.geometry.simplify(3)
part = part.to_crs(4326)
key = lambda s: os.path.dirname(str(s))
POLY = dict(zip(part.src.map(key), shapely.make_valid(part.geometry.values)))
for g in POLY.values(): shapely.prepare(g)

def nice(s):
    s = re.sub(r'-s\b', ' Sadar', str(s)).replace('daksin','Dakshin')
    return re.sub(r"(^|[\s.(-])([a-z])", lambda m: m.group(1)+m.group(2).upper(), s)
ALIAS = {'chattogram':'chittagong','cumilla':'comilla'}
def dist(d): return nice(ALIAS.get(str(d).lower(), str(d).lower()))

ROADZ = {'national':5,'regional':6,'zila':7,'upazila_pucca':9,'upazila_katcha':10,'union_pucca':10,'union_katcha':11,
         'village_a_pucca':12,'village_a_katcha':12,'village_b_pucca':12,'village_b_katcha':13}
PTZ = {'district_hq':6,'upazila_hq':8,'union_hq':11,'police_station':11,'upazila_health_complex':10,'growth_centre':11,
       'college':12,'high_school':12,'rural_market':12,'community_clinic':12,'family_welfare_centre':12,'post_office':12,
       'madrasa':13,'primary_school':13,'mosque':13,'ashrayan_or_other':13,'education_unspecified':13,'unknown_symbol':13}
BNDZ = {'union':10,'municipal':10,'international':5}
FIXED = {'rivers':9,'rivers_wide':7,'waterbodies':8,'chars':8,'settlements':11,'railways':6,'embankments':10}

def clip(geoms, srcs, kind):
    out = np.empty(len(geoms), dtype=object)
    srcs = np.array([key(x) for x in srcs])
    for s in set(srcs):
        P = POLY.get(s)
        idx = np.where(srcs == s)[0]
        if P is None: out[idx] = None; continue
        gs = geoms[idx]
        if kind == 'point':
            keep = shapely.contains(P, gs); out[idx] = np.where(keep, gs, None)
        else:
            inside = shapely.contains(P, gs)
            res = gs.copy()
            todo = ~inside
            if todo.any():
                try: res[todo] = shapely.intersection(gs[todo], P)
                except shapely.errors.GEOSException:
                    res[todo] = shapely.intersection(shapely.make_valid(gs[todo]), shapely.make_valid(P))
            out[idx] = res
    return out

def feats(job):
    layer, f = job
    g = gpd.read_file(f)
    if g.empty: return layer, []
    kind = 'point' if layer in ('points','labels') else 'other'
    geoms = clip(g.geometry.values, g.src.values, kind)
    rows = []
    for i, r in enumerate(g.itertuples()):
        geom = geoms[i]
        if geom is None or geom.is_empty: continue
        if layer in ('rivers_wide','waterbodies','chars','settlements'):
            geom = shapely.get_parts(geom); geom = [x for x in geom if x.geom_type=='Polygon']
            if not geom: continue
            geom = shapely.MultiPolygon(geom) if len(geom)>1 else geom[0]
        elif kind=='other':
            parts = [x for x in shapely.get_parts(geom) if x.geom_type=='LineString']
            if not parts: continue
            geom = shapely.MultiLineString(parts) if len(parts)>1 else parts[0]
        p = {'u': nice(r.upazila), 'd': dist(r.district)}
        if layer=='roads':
            c = r.rclass+'_'+r.surface if r.rclass in ('upazila','union','village_a','village_b') else r.rclass
            p['c']=c; z=ROADZ.get(c,12); tl='roads'
        elif layer=='boundaries':
            if r.btype not in BNDZ: continue
            p['c']=r.btype; z=BNDZ[r.btype]; tl='boundaries'
        elif layer=='points':
            p['c']=r.fclass; z=PTZ.get(r.fclass,13); tl='points'
            if isinstance(r.name,str) and r.name: p['name']=r.name
        elif layer=='labels':
            if r.kind=='neighbour': continue
            t=str(r.text)
            if re.search(r'kilomet|^\d+(\.\d+)?\s*(km|miles?)$', t, re.I): continue
            p['c']=r.kind; p['t']=t; z=12 if r.kind=='place' else 13; tl='labels'
        else:
            z=FIXED[layer]; tl = 'water' if layer in ('rivers_wide','waterbodies','chars') else layer
            if tl=='water': p['c']=layer
        rows.append((tl, json.dumps({'type':'Feature','tippecanoe':{'minzoom':z,'layer':tl},'properties':p,
                                     'geometry':shapely.geometry.mapping(geom)}, separators=(',',':'))))
    return layer, rows

_DCACHE = {}
def dissolved(col):
    """merge upazila outlines into districts/divisions, closing the ~2 m seams between neighbours"""
    if col not in _DCACHE:
        u = part[list(dict.fromkeys([col, 'division_n', 'geometry']))].to_crs(32646)
        d = u.dissolve(col, aggfunc='first')
        geoms = []
        for gm in d.geometry:
            gm = shapely.make_valid(gm).buffer(30, resolution=2).buffer(-30, resolution=2)
            polys = [shapely.Polygon(p.exterior, [h for h in p.interiors if shapely.Polygon(h).area > 1e6]) for p in shapely.get_parts(gm) if p.geom_type=='Polygon']
            geoms.append(shapely.MultiPolygon(polys) if len(polys) > 1 else polys[0])
        d['geometry'] = geoms
        _DCACHE[col] = d.set_crs(32646, allow_override=True).to_crs(4326)
    return _DCACHE[col]

if __name__=='__main__':
    jobs = [(l,f) for l in ['roads','boundaries','rivers','rivers_wide','waterbodies','chars','settlements','railways','embankments','points','labels']
            for f in sorted(glob.glob(f'{SHP}/*/lged_{l}.shp'))]
    fh = {}; n = {}
    with Pool() as pool:
        for layer, rows in pool.imap_unordered(feats, jobs):
            for tl, line in rows:
                if tl not in fh: fh[tl] = open(f'{OUT}/geojson/{tl}.geojsonl','w')
                fh[tl].write(line+'\n'); n[tl]=n.get(tl,0)+1
            print(layer, 'ok', flush=True)
    for h in fh.values(): h.close()
    # admin polygons from the partition
    part['upazila_n'] = part.upazila.map(nice); part['district_n'] = part.district.map(dist); part['division_n'] = part.division.str.title()
    with open(f'{OUT}/geojson/admin.geojsonl','w') as h:
        for r in part.itertuples():
            h.write(json.dumps({'type':'Feature','tippecanoe':{'minzoom':7,'layer':'upazila'},
                'properties':{'name':r.upazila_n,'d':r.district_n,'v':r.division_n,'m':r.method},
                'geometry':shapely.geometry.mapping(r.geometry)},separators=(',',':'))+'\n')
        for col, lay, z in (('district_n','district',5),('division_n','division',0)):
            dd = dissolved(col)
            for name, r in dd.iterrows():
                h.write(json.dumps({'type':'Feature','tippecanoe':{'minzoom':z,'layer':lay},
                    'properties':{'name':name, **({'v':r.division_n} if lay=='district' else {})},
                    'geometry':shapely.geometry.mapping(shapely.make_valid(r.geometry))},separators=(',',':'))+'\n')
    nd = gpd.GeoSeries(nodata, crs=32646).to_crs(4326)
    with open(f'{OUT}/geojson/nodata.geojsonl','w') as h:
        for geom in nd:
            h.write(json.dumps({'type':'Feature','tippecanoe':{'minzoom':0,'layer':'nodata'},'properties':{},
                'geometry':shapely.geometry.mapping(geom)})+'\n')
    # label points for admin names
    with open(f'{OUT}/geojson/admin_labels.geojsonl','w') as h:
        for r in part.itertuples():
            pt = r.geometry.representative_point()
            h.write(json.dumps({'type':'Feature','tippecanoe':{'minzoom':8,'layer':'admin_labels'},'properties':{'name':r.upazila_n,'k':'upazila'},'geometry':shapely.geometry.mapping(pt)})+'\n')
        for col, k, z in (('district_n','district',6),):
            for name, r in dissolved(col).iterrows():
                pt = r.geometry.representative_point()
                h.write(json.dumps({'type':'Feature','tippecanoe':{'minzoom':z,'maxzoom':9,'layer':'admin_labels'},'properties':{'name':name,'k':k},'geometry':shapely.geometry.mapping(pt)})+'\n')
    # search index
    places = []
    rb = lambda g: [round(x,4) for x in g.bounds]
    for r in part.itertuples():
        places.append({'kind':'upazila','name':r.upazila_n,'d':r.district_n,'label':f'{r.upazila_n} (upazila, {r.district_n})','bbox':[rb(r.geometry)[:2],rb(r.geometry)[2:]]})
    for name, r in dissolved('district_n').iterrows():
        b = rb(r.geometry); places.append({'kind':'district','name':name,'label':f'{name} (district)','bbox':[b[:2],b[2:]]})
    for name, r in dissolved('division_n').iterrows():
        b = rb(r.geometry); places.append({'kind':'division','name':name,'label':f'{name} (division)','bbox':[b[:2],b[2:]]})
    places.sort(key=lambda p: p['label'])
    json.dump(places, open(f'{OUT}/places.json','w'), separators=(',',':'))
    print(n, len(places), 'places')

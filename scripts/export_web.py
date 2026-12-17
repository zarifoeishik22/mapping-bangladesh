"""Export the LGED shapefiles to compact per-district JSON for the web viewer.
Coordinates: integer 1e-5 deg, delta-encoded. Geometry is simplified (~5 m for lines) -
the shapefiles remain the full-resolution product."""
import sys, glob, json, re, os, collections
import geopandas as gpd, numpy as np, shapely
from shapely.geometry import LineString, Polygon

SRC, OUT = sys.argv[1], sys.argv[2]
Q = 1e5
TOL = {'roads':4.5e-5,'boundaries':4.5e-5,'rivers':5e-5,'railways':4.5e-5,'embankments':5e-5,
       'rivers_wide':7e-5,'waterbodies':7e-5,'chars':7e-5,'settlements':2.2e-4}
CLS = {'roads':'rclass','boundaries':'btype','points':'fclass','labels':'kind'}
ALIAS = {'chattogram':'chittagong','cumilla':'comilla'}  # newer folder spellings hold 1 upazila each
def slug(s): return re.sub(r'[^a-z0-9]+','_',str(s).lower()).strip('_')

def enc(coords):
    a = np.rint(np.asarray(coords)[:,:2]*Q).astype(np.int64)
    # drop repeated points
    keep = np.r_[True, (np.diff(a,axis=0)!=0).any(1)]; a = a[keep]
    d = np.diff(a,axis=0)
    return [int(a[0,0]),int(a[0,1])] + d.ravel().tolist() if len(a) else []

def parts(g, poly):
    if g is None or g.is_empty: return
    t = g.geom_type
    if t in ('MultiLineString','MultiPolygon','GeometryCollection'):
        for h in g.geoms: yield from parts(h, poly)
    elif t=='LineString' and not poly and len(g.coords)>=2: yield [enc(g.coords)]
    elif t=='Polygon' and poly and len(g.exterior.coords)>=4:
        yield [enc(g.exterior.coords)] + [enc(r.coords) for r in g.interiors if abs(Polygon(r).area)>TOL[LAYER]**2*30]

store = collections.defaultdict(lambda: collections.defaultdict(list))
meta = collections.defaultdict(lambda: {'upl':{},'up':set(),'bb':[999,999,-999,-999],'div':None,'name':None})
codes = collections.defaultdict(dict)
for LAYER in ['roads','boundaries','rivers','rivers_wide','waterbodies','chars','settlements','railways','embankments','points','labels']:
    for f in sorted(glob.glob(f'{SRC}/*/lged_{LAYER}.shp')):
        g = gpd.read_file(f)
        if g.empty: continue
        if LAYER=='settlements':
            g = g[g.geometry.to_crs(32646).area>6000]
        if LAYER in TOL:
            g['geometry'] = g.geometry.simplify(TOL[LAYER], preserve_topology=False)
        for r in g.itertuples():
            if r.geometry is None or r.geometry.is_empty: continue
            dist = ALIAS.get(str(r.district).lower(), r.district)
            did = slug(r.division)+'__'+slug(dist)
            m = meta[did]; m['div']=r.division; m['name']=dist; m['up'].add(r.upazila)
            b = r.geometry.bounds
            m['bb'] = [min(m['bb'][0],b[0]),min(m['bb'][1],b[1]),max(m['bb'][2],b[2]),max(m['bb'][3],b[3])]
            ups = meta[did]['upl']; ui = ups.setdefault(r.upazila, len(ups))
            if LAYER=='points':
                cl = codes[LAYER].setdefault(r.fclass,len(codes[LAYER]))
                x,y = r.geometry.x, r.geometry.y
                store[did][LAYER].append([cl,ui,int(round(x*Q)),int(round(y*Q)),(r.name if isinstance(r.name,str) else '')[:40]])
            elif LAYER=='labels':
                if r.kind=='neighbour': continue
                cl = codes[LAYER].setdefault(r.kind,len(codes[LAYER]))
                p = r.geometry.centroid if r.geometry.geom_type!='Point' else r.geometry
                store[did][LAYER].append([cl,ui,int(round(p.x*Q)),int(round(p.y*Q)),str(r.text)[:30],round(float(r.size),1),int(round(float(r.angle)))])
            else:
                key = (r.rclass+'_'+r.surface if r.rclass in ('upazila','union','village_a','village_b') else r.rclass) if LAYER=='roads' else (getattr(r, CLS[LAYER]) if LAYER in CLS else '')
                cl = codes[LAYER].setdefault(key,len(codes[LAYER])) if LAYER in CLS else 0
                for p in parts(r.geometry, LAYER in ('rivers_wide','waterbodies','chars','settlements')):
                    store[did][LAYER].append([cl,ui]+p)
    print(LAYER,'done',flush=True)

os.makedirs(OUT+'/d',exist_ok=True)
tot=0; idx=[]
for did,layers in sorted(store.items()):
    s = json.dumps(layers,separators=(',',':'),ensure_ascii=False)
    open(f'{OUT}/d/{did}.json','w').write(s); tot+=len(s)
    m=meta[did]; idx.append({'id':did,'division':m['div'],'district':m['name'],'upazilas':[u for u,_ in sorted(m['upl'].items(),key=lambda kv:kv[1])],'bbox':[round(v,4) for v in m['bb']],'kb':len(s)//1024})
json.dump({'districts':idx,'codes':{k:list(v) for k,v in codes.items()}},open(OUT+'/index.json','w'),ensure_ascii=False,separators=(',',':'))
print('total MB',tot/1e6,'districts',len(idx))

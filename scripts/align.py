"""Bring LGED's sheets onto the ground.

LGED's own georeferencing drifts smoothly across the country: the correction is about 75 m west in Khulna, 65 m
south in Dhaka and 280 m north in Panchagarh.  The drift is measured against OpenStreetMap's roads (traced from satellite pictures) and removed with one smooth
nationwide correction, so sheets that met before still meet afterwards.

    python align.py fit   UPAZILA_DATA PARTITION.pkl OSM_ROADS.shp FIELD.json
    python align.py apply UPAZILA_DATA PARTITION.pkl UNIONS.gpkg ADM3 ADM2 FIELD.json OUTDIR
"""
import sys, os, json, gzip, glob, pickle, warnings
from concurrent.futures import ProcessPoolExecutor
import numpy as np, shapely, geopandas as gpd, pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree
warnings.filterwarnings('ignore')

M, DEG = 32646, 4326
fwd, back = Transformer.from_crs(DEG, M, always_xy=True), Transformer.from_crs(M, DEG, always_xy=True)
MAIN = ('rd_national', 'rd_regional', 'rd_zila', 'rd_upz_p', 'rd_upz_k')
STREETS = ('motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'unclassified', 'residential')
DEGREE = 4


def terms(xy):
    x, y = (xy[:, 0] - 2.5e5) / 2e5, (xy[:, 1] - 2.62e6) / 3e5
    return np.stack([x ** i * y ** j for i in range(DEGREE + 1) for j in range(DEGREE + 1 - i)], 1)


def shift(field, xy):
    """metres to add to LGED's metric coordinates; held steady beyond the edge of the country"""
    xy = np.clip(xy, field['low'], field['high'])
    return terms(xy) @ np.asarray(field['k'])


def mover(field, metric=False):
    def f(a):
        a = np.asarray(a, float)
        if metric:
            return a + shift(field, a)
        m = np.stack(fwd.transform(a[:, 0], a[:, 1]), 1)
        m += shift(field, m)
        return np.stack(back.transform(m[:, 0], m[:, 1]), 1)
    return f


def samples(lines, step):
    L = shapely.length(lines)
    n = np.maximum(1, (L / step).astype(int))
    i = np.repeat(np.arange(len(lines)), n)
    k = np.concatenate([np.arange(m) for m in n])
    return shapely.get_coordinates(shapely.line_interpolate_point(lines[i], (k + .5) / n[i], normalized=True)), i


def sheet_roads(path):
    d = json.loads(gzip.decompress(open(path, 'rb').read()))
    g = [f['geometry']['coordinates'] for f in d['data']['features'] if f['properties']['c'] in MAIN]
    g = [np.stack(fwd.transform(*np.asarray(p, float).T), 1) for p in g if len(p) > 1]
    return path, samples(np.array([shapely.LineString(p) for p in g]), 150)[0] if g else np.zeros((0, 2))


def best(job):
    """the shift (within reach of the start value) that puts most of a sheet's roads within 40 m of a street"""
    lg, street, reach = job
    if len(lg) < 60 or len(street) < 200:
        return None
    tree, top = cKDTree(street), (-1, 0, 0)
    score = lambda x, y: np.isfinite(tree.query(lg + (x, y), distance_upper_bound=40)[0]).mean()
    for step, span in ((40, reach), (10, 30)):
        cx, cy = top[1:]
        for x in np.arange(-span, span + 1, step):
            for y in np.arange(-span, span + 1, step):
                s = score(cx + x, cy + y)
                if s > top[0]:
                    top = (s, cx + x, cy + y)
    return (*top, score(0, 0), *lg.mean(0))


def fit(data, partition, roads, out):
    osm = gpd.read_file(roads, engine='pyogrio', columns=['fclass'], where="fclass IN ('%s')" % "','".join(STREETS)).to_crs(M)
    street = samples(osm.geometry.values, 50)[0]
    street = street[np.argsort(street[:, 0])]
    rng = np.random.default_rng(1)
    with ProcessPoolExecutor() as pool:
        lg = {os.path.relpath(p, data): a[rng.permutation(len(a))] for p, a in pool.map(sheet_roads, sorted(glob.glob(data + '/**/*.json.gz', recursive=True)), chunksize=8) if len(a)}
        # half of each sheet's sample is kept back to judge the result
        use, judge = {k: a[::2][:900] for k, a in lg.items()}, {k: a[1::2][:900] for k, a in lg.items()}
        def near(a, pad):
            lo, hi = a.min(0) - pad, a.max(0) + pad
            s = street[np.searchsorted(street[:, 0], lo[0]):np.searchsorted(street[:, 0], hi[0])]
            return s[(s[:, 1] > lo[1]) & (s[:, 1] < hi[1])]
        zero = np.zeros((terms(np.zeros((1, 2))).shape[1], 2))
        every = np.concatenate(list(lg.values()))
        field = dict(k=zero, low=(every.min(0)).tolist(), high=(every.max(0)).tolist())
        for reach in (400, 160, 120):
            jobs = {k: a + shift(field, a) for k, a in use.items()}
            r = [x for x in pool.map(best, [(a, near(a, reach + 80), reach) for a in jobs.values()], chunksize=4)]
            t = np.array([[*x, *use[k].mean(0)] for k, x in zip(jobs, r) if x])
            want = t[:, 1:3] + shift(field, t[:, 6:8])
            w = np.clip(t[:, 0] - .3, 0, None) ** 2                      # sheets that match nowhere say nothing
            A, k = terms(np.clip(t[:, 6:8], field['low'], field['high'])), field['k']
            for _ in range(40):                                          # robust least squares: odd sheets lose their say
                off = np.hypot(*(want - A @ k).T)
                v = np.sqrt(w / (1 + (off / 45) ** 2) ** 2)[:, None]
                k = np.linalg.lstsq(np.vstack([A * v, np.eye(A.shape[1]) * .05]), np.vstack([want * v, zero]), rcond=None)[0]
            field['k'] = k
            print('reach %d m: %d sheets with a clear match, typical miss %.0f m' % (reach, (w > .01).sum(), np.median(off[w > .01])), flush=True)
    within = lambda f: np.concatenate([cKDTree(near(a, 600)).query(a + (shift(f, a) if f else 0), distance_upper_bound=300)[0] for a in judge.values() if len(near(a, 600))])
    before, after = within(None), within(field)
    q = lambda d: 'within 20 m %.0f%%, 40 m %.0f%%, 80 m %.0f%%, median %.0f m' % (*(100 * (d < m).mean() for m in (20, 40, 80)), np.median(d))
    print('roads kept back for judging, before:', q(before)); print('                              after:', q(after))
    field['k'] = np.round(field['k'], 3).tolist()
    json.dump(field, open(out, 'w'))


def move_sheet(job):
    path, out, field = job
    d = json.loads(gzip.decompress(open(path, 'rb').read()))
    f = mover(field)
    def walk(c):
        c = [x for x in c if x != []]                      # a few sheets carry empty rings
        if not c:
            return c
        if isinstance(c[0], (int, float)):
            return np.round(f([c[:2]])[0], 6).tolist()
        if isinstance(c[0][0], (int, float)):
            return np.round(f([p[:2] for p in c]), 6).tolist()
        return [walk(x) for x in c]
    def geo(o):                                            # every geometry in the file, wherever it sits
        if isinstance(o, dict):
            if 'coordinates' in o and 'type' in o:
                o['coordinates'] = walk(o['coordinates'])
            else:
                for k, v in o.items():
                    if k == 'bounds' and isinstance(v, list) and len(v) == 4 and not isinstance(v[0], list):
                        o[k] = [*f([v[:2]])[0].round(6).tolist(), *f([v[2:]])[0].round(6).tolist()]
                    else:
                        geo(v)
        elif isinstance(o, list):
            for v in o:
                if isinstance(v, (dict, list)):
                    geo(v)
    geo(d)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'wb').write(gzip.compress(json.dumps(d, separators=(',', ':')).encode(), 6))


def apply(data, partition, unions, adm3, adm2, field, out):
    field = json.load(open(field))
    os.makedirs(out, exist_ok=True)
    moved = lambda g, crs: g.set_geometry(shapely.transform(g.geometry.values, mover(field, crs == M)), crs=crs) if len(g) else g
    paths = glob.glob(data + '/**/*.json.gz', recursive=True)
    with ProcessPoolExecutor() as pool:
        list(pool.map(move_sheet, [(p, os.path.join(out, 'upazila', os.path.relpath(p, data)), field) for p in paths], chunksize=4))
    for p in set(glob.glob(data + '/*')) - set(paths):
        if os.path.isfile(p):
            open(os.path.join(out, 'upazila', os.path.basename(p)), 'wb').write(open(p, 'rb').read())
    part, nodata = pickle.load(open(partition, 'rb'))
    crs = part.crs.to_epsg()
    pickle.dump((moved(part, crs), [shapely.transform(g, mover(field, True)) for g in nodata]), open(os.path.join(out, 'partition.pkl'), 'wb'))
    u = gpd.read_file(unions, engine='pyogrio')
    moved(u, u.crs.to_epsg()).to_file(os.path.join(out, 'unions.gpkg'), engine='pyogrio')
    for name, p in (('adm3', adm3), ('adm2', adm2)):       # kept in step with the sheets, so nothing opens up between them
        g = gpd.read_file(p, engine='pyogrio')
        moved(g, DEG).to_file(os.path.join(out, name + '.geojson'), driver='GeoJSON', engine='pyogrio')
    print('%d sheets moved' % len(paths))


if __name__ == '__main__':
    globals()[sys.argv[1]](*sys.argv[2:])

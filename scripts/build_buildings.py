"""Building footprints from OpenStreetMap, as tiles of their own (11 million shapes).

    python build_buildings.py GEOFABRIK_DIR OSM_ADMIN.pkl SITE

Writes SITE/building/{z}/{x}/{y}.pbf and marks in SITE/areas/has.json which upazilas have buildings.
  z14     every footprint, for a closer look
  z4-13   the same buildings drawn more simply: from afar tippecanoe swaps the smallest ones for fewer, slightly larger
          squares of the same total area, so towns and villages keep their weight at any scale
(c) OpenStreetMap contributors, ODbL.  Runs after build_tiles.py.
"""
import sys, os, json, shutil, subprocess, tempfile, warnings
import multiprocessing as mp
warnings.filterwarnings('ignore')
import numpy as np, pandas as pd, geopandas as gpd, pyogrio, shapely

TIP, STEP = os.environ.get('TIPPECANOE', 'tippecanoe'), 460_000
M2 = 111320 * 110600 * np.cos(np.radians(24))                          # square metres in a square degree
state = areas = None


def part(job):
    """one slice of the file: inside the country, over 5 square metres, simplified by about 0.4 m"""
    src, k, out = job
    g = pyogrio.read_dataframe(src, columns=[], skip_features=k * STEP, max_features=STEP).geometry.values
    c = shapely.centroid(g)
    ok = (shapely.area(g) * M2 >= 5) & shapely.contains(state, c)
    p = os.path.join(out, 'b%02d.fgb' % k)
    gpd.GeoDataFrame(geometry=shapely.simplify(g[ok], 4e-6), crs=4326).to_file(p, driver='FlatGeobuf', engine='pyogrio', SPATIAL_INDEX='NO')
    return p, int(ok.sum()), np.bincount(shapely.STRtree(areas).query(c[ok], predicate='within')[1], minlength=len(areas))


def main():
    global state, areas
    src, osm, site = sys.argv[1:4]
    src = os.path.join(src, 'gis_osm_buildings_a_free_1.shp')
    d = pd.read_pickle(osm)
    state = shapely.make_valid(d.geometry[d.level == '2'].iloc[0]); shapely.prepare(state)
    ids = [p['id'] for p in json.load(open(os.path.join(site, 'places.json'))) if p['kind'] == 'upazila']
    areas = np.array([shapely.geometry.shape(json.load(open(os.path.join(site, 'areas', i + '.json')))['g']).simplify(.0005) for i in ids])
    work = tempfile.mkdtemp()
    n = -(-pyogrio.read_info(src)['features'] // STEP)
    with mp.Pool() as pool:                                           # forked: state and areas are shared
        files, kept, count = zip(*pool.map(part, [(src, k, work) for k in range(n)], chunksize=1))
    count = np.sum(count, 0)
    print('%d buildings; upazilas without any: %s' % (sum(kept), [i for i, c in zip(ids, count) if not c]), flush=True)

    out = os.path.join(site, 'building')
    shutil.rmtree(out, ignore_errors=True)
    common = [TIP, '-q', '-f', '-l', 'building', '-r1', '-pf', '-pk', '-pC', '--coalesce', '--reorder', '-X', '-P']
    runs = [subprocess.Popen(common + a + list(files)) for a in (['-Z14', '-z14', '-e', out + '14'], ['-Z4', '-z13', '-D10', '-d10', '-e', out])]
    if any([r.wait() for r in runs]):
        sys.exit('tippecanoe failed')
    shutil.move(os.path.join(out + '14', '14'), os.path.join(out, '14'))
    shutil.rmtree(out + '14'); os.remove(os.path.join(out, 'metadata.json'))

    p = os.path.join(site, 'areas', 'has.json')
    h = json.load(open(p))
    if 'building' not in h['classes']:
        h['classes'].append('building')
    k = h['classes'].index('building') + 100
    for i, c in zip(ids, count):
        h['has'][i] = sorted(set(h['has'].get(i, [])) - {k} | ({k} if c else set()))
    json.dump(h, open(p, 'w'), separators=(',', ':'))
    shutil.rmtree(work)


if __name__ == '__main__':
    main()

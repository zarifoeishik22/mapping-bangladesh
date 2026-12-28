"""One ArcGIS file geodatabase with every layer of the joined map (for our own use, not part of the website).

    python build_gis.py UPAZILA_DATA PARTITION.pkl AREAS.pkl OUTDIR

Writes OUTDIR/MappingBangladesh.gdb (WGS 84) and OUTDIR/boundaries_shapefile/ for programs that cannot read a geodatabase.
"""
import sys, os, json, re, shutil, collections, warnings, pickle
import multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
warnings.filterwarnings('ignore')
import shapely, pandas as pd, geopandas as gpd
import build_tiles as T

STYLE = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web', 'app', 'style.js'), encoding='utf-8').read()
LABEL = dict(re.findall(r"\['(\w+)', '([^']+)'\]", STYLE[STYLE.index('export const LEGEND'):]))
GROUP = {'Roads': ('rd_', 'railway', 'embankment'), 'Water': ('river_', 'waterbody'), 'Land': ('forest', 'hill', 'char', 'settlement'),
         'Union_lines': ('b_union', 'b_municipal')}


def one(job):
    ident, path, clip = job
    out = []
    for layer, text in T.sheet((path, clip, clip)):
        if layer == 'nodata':
            continue
        f = json.loads(text)
        out.append((layer, f['properties']['c'], f['properties'].get('t', ''), ident, shapely.to_wkb(shapely.geometry.shape(f['geometry']))))
    return out


def main():
    data, partition, areas, out = sys.argv[1:5]
    clips, _, _ = T.territories(data, partition)
    e = pickle.load(open(areas, 'rb'))
    where = e['admin'].set_index('id')
    rows = collections.defaultdict(list)
    with mp.Pool() as pool:
        for part in pool.imap_unordered(one, [(i, p, c) for i, (p, c) in clips.items()], chunksize=4):
            for layer, c, t, ident, g in part:
                name = 'Places' if layer == 'point' else 'Names' if layer == 'label' else next(n for n, keys in GROUP.items() if c.startswith(keys))
                rows[name + ('_area' if name == 'Water' and layer == 'area' else '_line' if name == 'Water' else '')].append((c, t, ident, g))
    for ident, lines in e['bridges'].items():
        rows['Union_lines'] += [('b_union', 'gap closed by estimate', ident, shapely.to_wkb(g)) for g in lines]
    for ident, own in e['lines'].items():
        rows['Union_lines'] += [(c, '', ident, shapely.to_wkb(g)) for c, lines in own.items() for g in lines]
    os.makedirs(out, exist_ok=True)
    gdb, shp = os.path.join(out, 'MappingBangladesh.gdb'), os.path.join(out, 'boundaries_shapefile')
    for d in (gdb, shp):
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(shp)
    count = {}

    def save(d, name, also=False):
        flat = d.geometry.geom_type.str.replace('Multi', '').iloc[0]           # one geometry type per layer
        if flat == 'Polygon':                                                  # valid on the geodatabase's own grid: 1 cm
            d = d.assign(geometry=shapely.set_precision(shapely.make_valid(d.geometry.values), 1e-7)); d = d[d.geometry.area > 0]
        d = d.reset_index(drop=True); count[name] = len(d)
        kind = flat if flat == 'Point' else 'Multi' + flat
        if flat != 'Point':
            d['geometry'] = [g if g.geom_type == kind else getattr(shapely, kind)([p for p in shapely.get_parts(g) if p.geom_type == flat]) for g in d.geometry]
        d.to_file(gdb, layer=name, driver='OpenFileGDB', engine='pyogrio', geometry_type=kind)
        if also:
            d.to_file(os.path.join(shp, name + '.shp'), engine='pyogrio', encoding='utf-8')

    up = pd.concat([e['admin'].assign(source='LGED, corrected with OpenStreetMap'), e['lost'].assign(source=['OpenStreetMap, divided with geoBoundaries' if k == 'thana' else 'OpenStreetMap' for k in e['lost'].nomap])])[['name', 'district', 'division', 'source', 'id', 'geometry']]
    save(gpd.GeoDataFrame(up, crs=4326), 'Upazila', True)
    for col in ('district', 'division'):
        save(e['regions'][col].reset_index().rename(columns={col: 'name'})[['name'] + (['division'] if col == 'district' else []) + ['geometry']], col.title(), True)
    save(gpd.GeoDataFrame(geometry=[e['border']], crs=32646).to_crs(4326).assign(name='International boundary'), 'International_boundary', True)
    un = e['unions'].copy(); un['upazila'] = un.uid.str.split('~').str[0]
    for c in ('name', 'district', 'division'):
        un['u_' + c] = un.upazila.map(where[c])
    un = un.rename(columns=dict(u_name='upz_name', u_district='district', u_division='division'))[['name', 'kind', 'upz_name', 'district', 'division', 'uid', 'geometry']]
    save(un, 'Union_area', True)
    for name, r in rows.items():
        d = gpd.GeoDataFrame(dict(code=[x[0] for x in r], type=[LABEL.get(x[0], x[0]) for x in r], text=[x[1] for x in r], upazila=[where.name.get(x[2], x[2]) for x in r],
                                  district=[where.district.get(x[2], '') for x in r]), geometry=shapely.from_wkb([x[3] for x in r]), crs=4326)
        if not d.text.any():
            d = d.drop(columns='text')
        save(d, name)
    print(count)


if __name__ == '__main__':
    main()

"""Stitch every upazila sheet into one national vector tile set.

    python build_tiles.py UPAZILA_DATA PARTITION.pkl AREAS.pkl GEOFABRIK_DIR SITE

UPAZILA_DATA is the output of build_upazilas.py.  Each sheet is trimmed to its own territory (the partition
cell) so neighbours do not draw on top of each other, and upazila / district / division outlines are drawn once
from the partition.  AREAS.pkl (build_areas.py) adds the union areas and the upazilas without an LGED map, and
build_fill.py adds what OpenStreetMap has and LGED does not.  Writes
  SITE/tiles/{z}/{x}/{y}.pbf          the map: features appear step by step as people zoom in
  SITE/far/THEME/{z}/{x}/{y}.pbf      every feature already from z4, for the map maker, split by theme so that only
                                      what is switched on is downloaded
  SITE/places.json, SITE/areas/has.json   search list and notes; which features each upazila has (for the legend)
"""
import sys, os, re, json, gzip, math, pickle, shutil, subprocess, tempfile, collections
import multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import numpy as np, pandas as pd, cv2, shapely, shapely.ops, geopandas as gpd
from shapely.geometry import shape, mapping
import build_upazilas as U, build_fill

# first tile zoom each class is stored at (the page style decides when it is actually drawn)
LINE_Z = {'metro': 8, 'rd_street': 12, 'rd_path': 13, 'rd_national': 4, 'b_international': 4, 'rd_regional': 6, 'rd_zila': 7, 'railway': 7, 'rd_upz_p': 9, 'rd_upz_k': 9,
          'b_union': 10, 'b_municipal': 10, 'embankment': 11, 'river_small': 11, 'rd_un_p': 11, 'rd_un_k': 11,
          'rd_va_p': 12, 'rd_va_k': 12, 'rd_vb_p': 13, 'rd_vb_k': 13}
POINT_Z = {'airport': 6, 'station': 8, 'ferry': 9, 'bus': 10, 'hospital': 11, 'university': 11, 'fire': 11, 'temple': 12, 'church': 12, 'pagoda': 12, 'sight': 12, 'bank': 13, 'hq_district': 6, 'hq_upazila': 8, 'hq_union': 10, 'growth': 10, 'market': 11, 'uhc': 11, 'police': 11, 'college': 11,
           'post': 11, 'fwc': 11, 'high': 12, 'madrasa': 12, 'mosque': 12, 'clinic': 12, 'ashrayan': 12, 'primary': 13, 'school': 13}
LABEL_Z = {'river': 8, 'main': 11, 'street': 13, 'lbl_upazila': 8, 'lbl_union': 10, 'lbl_place': 12}
AREA_Z = {   # (square km over which, first zoom); smaller pieces only appear close up so the country view stays clean
    'river_wide': ((2, 5), (.5, 7), (.1, 9), (0, 10)), 'forest': ((5, 6), (1, 8), (0, 10)), 'hill': ((5, 6), (1, 8), (0, 10)),
    'waterbody': ((2, 7), (.5, 9), (0, 11)), 'char': ((2, 7), (.5, 9), (0, 10)), 'settlement': ((0, 10),),
    'park': ((1, 8), (.1, 10), (0, 11)), 'works': ((1, 8), (.1, 10), (0, 11)), 'pond': ((0, 13),),
}
# themes of the map maker's tiles: layer, class -> theme (the page asks only for the themes it shows; see FAR in web/app/style.js)
THEME = {'point': 'point', 'label': 'name', 'rivername': 'name', 'roadname': 'name', 'area': 'land', 'line': 'road',
         'pond': 'pond', 'river_small': 'khal', **dict.fromkeys(('rd_va_p', 'rd_va_k', 'rd_vb_p', 'rd_vb_k', 'rd_street', 'rd_path'), 'lane')}
THEMES = {'land': 9, 'road': 10, 'lane': 10, 'khal': 10, 'pond': 10, 'point': 10, 'name': 10}     # last zoom stored
TIP = os.environ.get('TIPPECANOE', 'tippecanoe')
BY_ZOOM = json.dumps({'*': ['any'] + [['all', ['==', 'z', z], ['>=', '$zoom', z]] for z in range(14)]})
NEAR, REACH = 0.0005, 0.015            # degrees: about 50 m and 1.5 km


def line(layer, z, geom, **props):
    # the first zoom travels as a plain attribute and is applied by a filter: tippecanoe 2.49 silently keeps one
    # feature per tile when features carry their own "tippecanoe": {"minzoom": ...}
    return layer, json.dumps({'type': 'Feature', 'properties': dict(props, z=z), 'geometry': geom}, separators=(',', ':'))


def coords(g):
    return shapely.transform(g, lambda a: a.round(5))


def blank(shapes, clip, step=0.004):
    """Large parts of a sheet's territory with nothing drawn at all (LGED's data stops short of the southern
    Sundarbans, for one): returned so the page can hatch them instead of showing them as empty land."""
    x0, y0, x1, y1 = clip.bounds
    size = (int((y1 - y0) / step) + 2, int((x1 - x0) / step) + 2)
    px = lambda c: ((np.asarray(c) - (x0, y0)) / step).round().astype(np.int32)
    drawn, ground = np.zeros(size, np.uint8), np.zeros(size, np.uint8)
    for g in shapes:
        if g.geom_type == 'Polygon':
            cv2.fillPoly(drawn, [px(g.exterior.coords)], 1)
        cv2.polylines(drawn, [px((g.exterior if g.geom_type == 'Polygon' else g).coords)], False, 1)
    for part in shapely.get_parts(clip):
        if part.geom_type == 'Polygon':
            cv2.fillPoly(ground, [px(part.exterior.coords)], 1)
    disc = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    empty = ground & (1 - cv2.dilate(drawn, disc(4)))                  # further than about 1.7 km from anything
    empty = cv2.morphologyEx(empty, cv2.MORPH_OPEN, disc(3))
    out = []
    for c in cv2.findContours(empty, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        if cv2.contourArea(c) * (step * 108) ** 2 < 40 or len(c) < 3:  # under 40 square km
            continue
        q = shapely.make_valid(shapely.Polygon(c[:, 0] * step + (x0, y0))).buffer(0.008).intersection(clip)
        out += [p for p in shapely.get_parts(q) if p.geom_type == 'Polygon']
    return out


def sheet(job):
    path, clip, border, ground = job
    d = json.loads(gzip.decompress(open(path, 'rb').read()))
    shapely.prepare(clip)
    out, shapes = [], []
    for f in d['data']['features']:
        p, k = f['properties'], f['properties']['k']
        c = p['c']
        if c in ('inside', 'outside', 'b_upazila'):      # upazila outlines come once, from the partition
            continue
        g = shape(f['geometry'])
        if k in ('point', 'label'):
            if not clip.contains(g):
                continue
            if k == 'point':
                out.append(line('point', POINT_Z[c], f['geometry'], c=c))
            else:
                t = p['t']
                if c == 'lbl_upazila' and t == t.upper():
                    t = U.nice(t)
                out.append(line('label', LABEL_Z[c], f['geometry'], c=c, t=t, anchor=p['anchor']))
            continue
        if not clip.contains(g):
            g = shapely.make_valid(g).intersection(clip)
        if c == 'b_international':      # some sheets use that line style far inland
            g = g.intersection(border)
            shapes += [('intl', shapely.to_wkb(q)) for q in shapely.get_parts(g) if q.geom_type == 'LineString' and not q.is_empty]
            continue
        want = 'LineString' if k == 'line' else 'Polygon'
        for q in shapely.get_parts(g):
            if q.geom_type != want or q.is_empty:
                continue
            if k == 'line':
                out.append(line('line', LINE_Z[c], mapping(coords(q)), c=c))
            else:
                km2 = q.area * 111.32 * 110.6 * math.cos(math.radians(q.centroid.y))
                z = next(z for over, z in AREA_Z[c] if km2 >= over)
                out.append(line('area', z, mapping(coords(q)), c=c))
            if not c.startswith('b_'):
                shapes.append(q)
    out += [('intl', s[1]) for s in shapes if type(s) is tuple]
    out += [line('nodata', 4, mapping(coords(q))) for b in blank([s for s in shapes if type(s) is not tuple], clip)
            for q in shapely.get_parts(shapely.make_valid(b).intersection(ground)) if q.geom_type == 'Polygon']
    return out


def frontier(lines, regions):
    """One clean international boundary: the country's own outline wherever the sheets mark the frontier next to it.
    (The line on each sheet is drawn by hand and strays up to a few km from the outline used everywhere else.)"""
    m = lambda g: gpd.GeoSeries(g, crs=4326).to_crs(32646).values
    near = shapely.union_all([g.buffer(3000) for g in shapely.simplify(m(lines), 100)])
    country = shapely.union_all(m(list(regions.geometry))).buffer(60).buffer(-60)
    edge = max(shapely.get_parts(country), key=lambda p: p.area).exterior
    on = [(edge.project(shapely.Point(p.coords[0])), edge.project(shapely.Point(p.coords[-1])))
          for p in shapely.get_parts(shapely.line_merge(edge.intersection(near))) if p.length > 1500]
    on = sorted((a, b) if a <= b else (a, b + edge.length) for a, b in on)
    runs = []
    for a, b in on:                                                    # short gaps between sheets are closed
        if runs and a - runs[-1][1] < 25000:
            runs[-1][1] = max(runs[-1][1], b)
        else:
            runs.append([a, b])
    if len(runs) > 1 and runs[0][0] + edge.length - runs[-1][1] < 25000:
        runs[0][0] = runs.pop()[0] - edge.length
    twice = shapely.LineString(list(edge.coords)[:-1] + list(edge.coords) )
    out = []
    for a, b in runs:
        a, b = (a + edge.length, b + edge.length) if a < 0 else (a, b)
        out.append(shapely.ops.substring(twice, a, b))
    return gpd.GeoSeries(out, crs=32646).to_crs(4326).values, sum(g.length for g in out) / 1000


def territories(data, partition):
    """id -> the area each sheet may draw in, plus the admin polygons."""
    part, nodata = pickle.load(open(partition, 'rb'))
    part['geometry'] = part.geometry.simplify(3)
    part = part.to_crs(4326)
    jobs = list(U.jobs('', partition, ''))
    cell, how = {}, {}
    for r in part.itertuples():
        k = os.path.dirname(str(r.src))
        cell[k] = shapely.union_all([cell.get(k, shapely.Polygon()), shapely.make_valid(r.geometry)])
        how[k] = r.method
    trusted = [g for k, g in cell.items() if how[k] == 'own boundary']
    everyone = list(cell.values())
    trees = shapely.STRtree(trusted), shapely.STRtree(everyone)
    clips, admin = {}, []
    for src, ident, info, *_ in jobs:
        path = os.path.join(data, ident + '.json.gz')
        if not os.path.exists(path):
            continue
        k = os.path.dirname(src)
        own = cell.get(k)
        if own is not None and how[k] == 'own boundary':
            clip = own.buffer(NEAR, quad_segs=2)
        else:                     # approximate outline: let the sheet reach past it, but never into a trusted neighbour
            if own is None:       # no outline at all: everything on the sheet that nobody else holds
                b = json.loads(gzip.decompress(open(path, 'rb').read()))['bounds']
                area, tree, held = shapely.box(*b), trees[1], everyone
            else:
                area, tree, held = own.buffer(REACH, quad_segs=2), trees[0], trusted
            taken = shapely.union_all([held[i] for i in tree.query(area, predicate='intersects')])
            clip = area.difference(taken)
            if own is not None:
                clip = clip.union(own.buffer(NEAR, quad_segs=2))
        clips[ident] = (path, shapely.make_valid(clip))
        if own is not None:
            admin.append(dict(id=ident, name=info['name'], district=info['district'], division=info['division'], geometry=own))
    return clips, gpd.GeoDataFrame(admin, crs=4326), gpd.GeoSeries(nodata, crs=32646).to_crs(4326)


def dissolve(admin, col):
    """merge upazila cells into districts / divisions, closing the metre-wide seams between neighbours"""
    u = admin[list(dict.fromkeys([col, 'division', 'geometry']))].to_crs(32646).dissolve(col, aggfunc='first')
    geoms = []
    for g in u.geometry:
        g = shapely.make_valid(g).buffer(30, quad_segs=2).buffer(-30, quad_segs=2)
        polys = [shapely.Polygon(p.exterior, [h for h in p.interiors if shapely.Polygon(h).area > 1e6])
                 for p in shapely.get_parts(g) if p.geom_type == 'Polygon']
        geoms.append(shapely.union_all(polys))
    u['geometry'] = geoms
    return u.set_crs(32646, allow_override=True).to_crs(4326)


def collect(job):
    ident, rest = job
    out = []
    for layer, text in sheet(rest):
        if layer == 'intl':
            out.append((layer, '', '', '', ident, text)); continue
        f = json.loads(text); p = f['properties']
        out.append((layer, p.get('c', ''), p.get('t', ''), p.get('anchor', ''), ident, shapely.to_wkb(shape(f['geometry']))))
    return out


def km2(g):
    return shapely.area(g) * 111.32 * 110.6 * np.cos(np.radians(shapely.get_y(shapely.centroid(g))))


def first_zoom(d):
    """first tile zoom of every feature, by class and, for areas, by size"""
    z = np.array(d.c.map({**LINE_Z, **POINT_Z, **LABEL_Z}), float)
    area = (d.layer == 'area').values
    size = km2(d.geometry.values[area])
    c = d.c.values[area]
    o = np.zeros(len(size))
    for k in set(c):
        i = c == k
        o[i] = np.select([size[i] >= over for over, _ in AREA_Z[k]], [q for _, q in AREA_Z[k]])
    z[area] = o
    return z.astype(int)


def spaced(d, pixels=12):
    """Names cannot overlap, so from far away most could never be drawn, and too many in one tile break the page.
    The first zoom at which a name is the first of its kind in its grid cell."""
    xy, z = shapely.get_coordinates(shapely.point_on_surface(d.geometry.values)), np.full(len(d), 10)
    for zoom in range(9, 3, -1):
        cell = pd.DataFrame(np.floor(xy / (360 / 2 ** zoom * pixels / 512)).astype(int)).assign(c=d.c.values)
        z[~cell.duplicated().values] = zoom
    return z


def pieces(names, areas, inset=250):
    """The map maker drops a name whose road leaves the area being cut, so a highway through an upazila would have no name.
    The same names once more, cut to each area and kept clear of its edge; the page does not write a name twice in one place."""
    lines, g = names.to_crs(32646), areas.to_crs(32646).geometry.buffer(-inset).values
    i, k = shapely.STRtree(g).query(lines.geometry.values, predicate='crosses')
    out = names.iloc[i].copy()
    parts = shapely.line_merge(shapely.intersection(lines.geometry.values[i], g[k]))
    out['geometry'] = gpd.GeoSeries(parts, crs=32646, index=out.index).to_crs(4326)
    out = out.explode(ignore_index=True)
    return out[(out.geom_type == 'LineString') & (out.to_crs(32646).length > 500)]


def far_tiles(d, site, work, themes, areas):
    """every feature at every zoom, for the map maker: nothing is dropped, only drawn more simply"""
    cols, jobs, runs = ['c', 'n', 'b', 'r', 'o', 'anchor'], [], []
    d = d[~d.c.isin(['b_international', 'rd_national'])]
    for theme in themes:
        parts = []
        for layer, g in d[d.theme == theme].groupby('layer'):
            if theme == 'name':
                if layer == 'roadname':
                    g = pd.concat([g, *(pieces(g[g.c == 'main'], a) for a in areas)], ignore_index=True)
                # the most important first; along a line the longest, as only those have room for their name
                g = g.assign(k=-g.length if layer in ('roadname', 'rivername') else g.r).sort_values('k', kind='stable')
                g = g.assign(z=spaced(g))
            p = os.path.join(work, 'far_%s_%s.geojsonl' % (theme, layer))
            jobs.append((p, g, cols + ['z'] * (theme == 'name'))); parts += ['-L', '%s:%s' % (layer, p)]
        out = os.path.join(site, 'far', theme)
        shutil.rmtree(out, ignore_errors=True)
        # points stay single: the page tests each one against the cut, and a merged group would vanish as a whole
        how = ['-j', BY_ZOOM] if theme == 'name' else ['--reorder'] if theme == 'point' else ['--coalesce', '--reorder']
        runs.append([TIP, '-q', '-f', '-Z4', '-z%d' % THEMES[theme], '-r1', '-pf', '-pk', '-pC', *how, '-e', out] + parts)
    os.makedirs(os.path.join(site, 'far'), exist_ok=True)
    return jobs, runs


def write(path, d, cols):
    geo = shapely.to_geojson(shapely.set_precision(d.geometry.values, 1e-6, mode='pointwise'))
    vals = zip(*[d[c].tolist() for c in cols])
    with open(path, 'w') as f:
        for v, g in zip(vals, geo):
            f.write('{"type":"Feature","properties":%s,"geometry":%s}\n' % (json.dumps({k: x for k, x in zip(cols, v) if x not in ('', 0)}, ensure_ascii=False), g))


def main():
    data, partition, areas, osm, site = sys.argv[1:6]
    clips, admin, nodata = territories(data, partition)
    extra = pickle.load(open(areas, 'rb'))
    admin = extra['admin']
    work = tempfile.mkdtemp()
    cache = os.environ.get('CACHE')                                    # keeps the slow first steps between runs
    kept, filled = (os.path.join(cache or work, n + '.pkl') for n in ('sheets', 'fill'))

    if not os.path.exists(kept):
        # the country's outer edge, about 5 km either side
        land = shapely.union_all(list(admin.geometry) + list(nodata)).buffer(0.003)
        border = shapely.union_all([p.exterior for p in shapely.get_parts(land)]).simplify(0.005).buffer(0.05)
        ground = dict(zip(admin.id, admin.geometry))                   # blank land stops at the shore
        with mp.Pool() as pool:
            rows = [r for part in pool.imap_unordered(collect, [(i, (path, clip, border, ground.get(i, clip))) for i, (path, clip) in clips.items()], chunksize=2) for r in part]
        d = gpd.GeoDataFrame(dict(zip(('layer', 'c', 't', 'anchor', 'id'), list(zip(*rows))[:5])), geometry=shapely.from_wkb([r[5] for r in rows]), crs=4326)
        intl, blanks = d.geometry[d.layer == 'intl'].values, d.geometry[d.layer == 'nodata'].values
        d = d[~d.layer.isin(['intl', 'nodata'])].reset_index(drop=True)
        pickle.dump((d, intl, blanks), open(kept, 'wb'))
    d, intl, blanks = pickle.load(open(kept, 'rb'))
    if not os.path.exists(filled):
        m = lambda g: gpd.GeoSeries(list(g), crs=4326).to_crs(32646).values
        lost = extra['lost'].to_crs(32646)
        country = shapely.union_all(shapely.make_valid(np.concatenate([m(admin.geometry), lost.geometry.values, m(nodata)])))
        build_fill.fill(osm, d.to_crs(32646), lost, m(blanks), m(nodata), country).to_crs(4326).to_pickle(filled)
    more = pd.read_pickle(filled)
    d = d[d.c != 'railway']                                            # OpenStreetMap's is the better one
    edge, length = frontier(intl, extra['regions']['division'])
    print('international boundary: %d pieces, %.0f km' % (len(edge), length), flush=True)

    # ---------- one table of everything
    plain = lambda c, layer, geoms, **k: gpd.GeoDataFrame(dict(layer=layer, c=c, **k), geometry=list(geoms), crs=4326, index=range(len(geoms)))
    bridges = [g for lines in extra['bridges'].values() for g in lines]
    d = pd.concat([d.rename(columns=dict(t='n')).assign(o=0), more.assign(o=1), plain('b_international', 'line', edge), plain('b_union', 'line', bridges)], ignore_index=True)
    for k in ('n', 'b', 'anchor', 'id'):
        d[k] = d[k].fillna('')
    for k in ('o', 'r'):
        d[k] = d[k].fillna(0).astype(int)
    d.loc[(d.layer == 'label') & (d.anchor == ''), 'anchor'] = 'center'
    d['z'] = first_zoom(d)
    d['theme'] = d.c.map(THEME).fillna(d.layer.map(THEME))
    every = pd.concat([admin, extra['lost']], ignore_index=True)

    # ---------- which features each upazila has; numbers from 100 up: from OpenStreetMap
    classes = sorted(set(d.c)); num = {c: i for i, c in enumerate(classes)}
    own = d[d.id != ''][['id', 'c', 'o']].drop_duplicates()
    rest = d[(d.id == '') & (d.c != 'b_international')]
    i, j = shapely.STRtree(every.geometry.values).query(rest.geometry.values, predicate='intersects')
    rest = pd.DataFrame(dict(id=every.id.values[j], c=rest.c.values[i], o=rest.o.values[i])).drop_duplicates()
    has = pd.concat([own, rest]); has['k'] = has.c.map(num) + 100 * has.o
    os.makedirs(os.path.join(site, 'areas'), exist_ok=True)
    json.dump(dict(classes=classes, has={k: sorted(set(v)) for k, v in has.groupby('id').k}), open(os.path.join(site, 'areas', 'has.json'), 'w'), separators=(',', ':'))

    # ---------- files for tippecanoe
    cols = ['c', 'n', 'b', 'r', 'o', 'anchor']
    jobs = [(os.path.join(work, layer + '.geojsonl'), g, [*cols, 'z']) for layer, g in d.groupby('layer')]
    if cache:
        d.to_pickle(os.path.join(cache, 'table.pkl'))
    more_jobs, far = far_tiles(d, site, work, THEMES, [every, extra['unions']])
    jobs += more_jobs
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(write, *zip(*jobs)))
    files = {}

    def put(layer, text):
        if layer not in files:
            files[layer] = open(os.path.join(work, layer + '.geojsonl'), 'w')
        files[layer].write(text + '\n')

    box4 = lambda g: [round(v, 4) for v in g.bounds]
    notes = {}
    for ident, (path, _) in clips.items():
        q = json.loads(gzip.decompress(open(path, 'rb').read()))
        keep = [n for n in q['notes'] if not n.startswith('The boundary on this sheet')]
        if q['outline'] is None:
            keep.append('The boundary here is approximate.')
        notes[ident] = keep
    places = []
    for r in every.itertuples():
        put(*line('upazila', 4, mapping(coords(r.geometry)), id=r.id))
        p = dict(kind='upazila', id=r.id, name=r.name, district=r.district, division=r.division, bbox=box4(r.geometry), notes=notes.get(r.id, []))
        if r.nomap:
            p.update(nomap=r.nomap, notes=['Less detail here: village roads and small services are not mapped yet.'])
        places.append(p)
    for r in extra['unions'].itertuples():
        put(*line('union', 9, mapping(coords(r.geometry)), id=r.uid))
    for col, z in (('district', 4), ('division', 0)):
        for name, r in extra['regions'][col].iterrows():
            put(*line(col, z, mapping(r.geometry), name=name))
            big = max(shapely.get_parts(r.geometry), key=lambda p: p.area)
            put(*line('admin_label', 4, mapping(big.representative_point()), k=col, name=name))
            places.append(dict(kind=col, name=name, division=r['division'] if col == 'district' else name, bbox=box4(r.geometry)))
    for f in files.values():
        f.close()

    common = [TIP, '-q', '-f', '-Z4', '-z13', '-r1', '-pf', '--drop-densest-as-needed', '-M', '900000', '-j', BY_ZOOM]
    named = lambda *names: [a for n in names for a in ('-L', '%s:%s' % (n, os.path.join(work, n + '.geojsonl')))]
    borders = named('upazila', 'district', 'division', 'union')
    rest = named('area', 'line', 'point', 'label', 'rivername', 'roadname', 'admin_label')
    runs = [common + ['--no-tiny-polygon-reduction', '-o', f'{work}/detail.mbtiles'] + rest,
            common + ['--detect-shared-borders', '-o', f'{work}/admin.mbtiles'] + borders] + far
    with ThreadPoolExecutor(3) as pool:
        if any(pool.map(subprocess.call, runs)):
            sys.exit('tippecanoe failed')
    tiles = os.path.join(site, 'tiles')
    shutil.rmtree(tiles, ignore_errors=True)
    subprocess.run([os.environ.get('TILEJOIN', 'tile-join'), '-q', '-f', '-pk', '-pC', '-e', tiles,
                    f'{work}/admin.mbtiles', f'{work}/detail.mbtiles'], check=True)
    for p in [tiles] + [os.path.join(site, 'far', t) for t in THEMES]:
        os.remove(os.path.join(p, 'metadata.json'))
    json.dump(places, open(os.path.join(site, 'places.json'), 'w'), separators=(',', ':'))
    shutil.rmtree(work)
    print('%d sheets stitched, %s' % (len(clips), dict(collections.Counter(p['kind'] for p in places))))


if __name__ == '__main__':
    main()

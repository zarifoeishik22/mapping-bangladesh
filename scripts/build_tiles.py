"""Stitch every upazila sheet into one national vector tile set.

    python build_tiles.py UPAZILA_DATA PARTITION.pkl SITE

UPAZILA_DATA is the output of build_upazilas.py.  Each sheet is trimmed to its own territory (the partition
cell) so neighbours do not draw on top of each other, and upazila / district / division outlines are drawn once
from the partition.  Writes SITE/tiles/{z}/{x}/{y}.pbf and SITE/places.json (search list and notes).
"""
import sys, os, re, json, gzip, math, pickle, shutil, subprocess, tempfile, collections
import multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cv2, shapely, geopandas as gpd
from shapely.geometry import shape, mapping
import build_upazilas as U

# first tile zoom each class is stored at (the page style decides when it is actually drawn)
LINE_Z = {'rd_national': 4, 'b_international': 4, 'rd_regional': 6, 'rd_zila': 7, 'railway': 7, 'rd_upz_p': 9, 'rd_upz_k': 9,
          'b_union': 10, 'b_municipal': 10, 'embankment': 11, 'river_small': 11, 'rd_un_p': 11, 'rd_un_k': 11,
          'rd_va_p': 12, 'rd_va_k': 12, 'rd_vb_p': 13, 'rd_vb_k': 13}
POINT_Z = {'hq_district': 6, 'hq_upazila': 8, 'hq_union': 10, 'growth': 10, 'market': 11, 'uhc': 11, 'police': 11, 'college': 11,
           'post': 11, 'fwc': 11, 'high': 12, 'madrasa': 12, 'mosque': 12, 'clinic': 12, 'ashrayan': 12, 'primary': 13, 'school': 13}
LABEL_Z = {'lbl_upazila': 8, 'lbl_union': 10, 'lbl_place': 12}
AREA_Z = {   # (square km over which, first zoom); smaller pieces only appear close up so the country view stays clean
    'river_wide': ((2, 5), (.5, 7), (.1, 9), (0, 10)), 'forest': ((5, 6), (1, 8), (0, 10)), 'hill': ((5, 6), (1, 8), (0, 10)),
    'waterbody': ((2, 7), (.5, 9), (0, 11)), 'char': ((2, 7), (.5, 9), (0, 10)), 'settlement': ((0, 10),),
}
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
    path, clip, border = job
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
    out += [line('nodata', 4, mapping(coords(q))) for q in blank(shapes, clip)]
    return out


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


def main():
    data, partition, site = sys.argv[1:4]
    clips, admin, nodata = territories(data, partition)
    work = tempfile.mkdtemp()
    files = {}

    def put(layer, text):
        if layer not in files:
            files[layer] = open(os.path.join(work, layer + '.geojsonl'), 'w')
        files[layer].write(text + '\n')

    # the country's outer edge, about 5 km either side
    land = shapely.union_all(list(admin.geometry) + list(nodata)).buffer(0.003)
    border = shapely.union_all([p.exterior for p in shapely.get_parts(land)]).simplify(0.005).buffer(0.05)
    with mp.Pool() as pool:
        for rows in pool.imap_unordered(sheet, [(path, clip, border) for path, clip in clips.values()], chunksize=2):
            for row in rows:
                put(*row)

    box4 = lambda g: [round(v, 4) for v in g.bounds]
    notes = {}
    for ident, (path, _) in clips.items():
        d = json.loads(gzip.decompress(open(path, 'rb').read()))
        keep = [n for n in d['notes'] if not n.startswith('The boundary on this sheet')]
        if d['outline'] is None:
            keep.append('The boundary here is approximate.')
        notes[ident] = keep
    places = []
    for r in admin.itertuples():
        put(*line('upazila', 7, mapping(r.geometry), id=r.id))
        places.append(dict(kind='upazila', id=r.id, name=r.name, district=r.district, division=r.division,
                           bbox=box4(r.geometry), notes=notes[r.id]))
    for col, z in (('district', 4), ('division', 0)):
        for name, r in dissolve(admin, col).iterrows():
            put(*line(col, z, mapping(r.geometry), name=name))
            big = max(shapely.get_parts(r.geometry), key=lambda p: p.area)
            put(*line('admin_label', 6 if col == 'district' else 4, mapping(big.representative_point()), k=col, name=name))
            places.append(dict(kind=col, name=name, division=r['division'] if col == 'district' else name, bbox=box4(r.geometry)))
    for g in nodata:
        put(*line('nodata', 4, mapping(g)))
    for f in files.values():
        f.close()

    tip = os.environ.get('TIPPECANOE', 'tippecanoe')
    by_zoom = json.dumps({'*': ['any'] + [['all', ['==', 'z', z], ['>=', '$zoom', z]] for z in range(14)]})
    common = [tip, '-q', '-f', '-Z4', '-z13', '-r1', '-pf', '--drop-densest-as-needed', '-M', '900000', '-j', by_zoom]
    named = lambda *names: [a for n in names if n in files for a in ('-L', '%s:%s' % (n, os.path.join(work, n + '.geojsonl')))]
    borders = named('upazila', 'district', 'division', 'nodata')
    rest = named('area', 'line', 'point', 'label', 'admin_label')
    subprocess.run(common + ['--detect-shared-borders', '-o', f'{work}/admin.mbtiles'] + borders, check=True)
    subprocess.run(common + ['--no-tiny-polygon-reduction', '-o', f'{work}/detail.mbtiles'] + rest, check=True)
    tiles = os.path.join(site, 'tiles')
    shutil.rmtree(tiles, ignore_errors=True)
    subprocess.run([os.environ.get('TILEJOIN', 'tile-join'), '-q', '-f', '-pk', '-pC', '-e', tiles,
                    f'{work}/admin.mbtiles', f'{work}/detail.mbtiles'], check=True)
    os.remove(os.path.join(tiles, 'metadata.json'))
    json.dump(places, open(os.path.join(site, 'places.json'), 'w'), separators=(',', ':'))
    if os.environ.get("KEEP"):
        print(work)
    else:
        shutil.rmtree(work)
    print('%d sheets stitched, %s' % (len(clips), dict(collections.Counter(p['kind'] for p in places))))


if __name__ == '__main__':
    main()

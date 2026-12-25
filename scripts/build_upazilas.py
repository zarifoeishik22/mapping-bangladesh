"""Build the data behind the zoomable upazila page for every LGED upazila GeoPDF.

    python build_upazilas.py PDF_ROOT PARTITION.pkl OUTDIR [--only TEXT]

PARTITION.pkl comes from build_outlines.py + build_partition.py (one outline per upazila map).
Writes OUTDIR/<division>/<district>/<upazila>.json.gz, OUTDIR/upazilas.json (the search list)
and OUTDIR/report.json (per-map counts and warnings).
"""
import sys, os, re, json, gzip, math, pickle, collections, traceback
import multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, pymupdf, shapely, geopandas as gpd, cv2
from shapely.geometry import LineString, Point, box
import extract_map as E
import pdf_layers as P

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B, H, R, N, S = 'Administrative boundary', 'Administrative headquarters', 'Physical infrastructure', 'Natural features', 'Socio-economic'
# legend rows in panel order: key, label, group
ROWS = [
    ('b_international', 'International boundary', B), ('b_upazila', 'Upazila boundary', B), ('b_union', 'Union boundary', B),
    ('b_municipal', 'Municipal boundary', B),
    ('hq_district', 'District HQ', H), ('hq_upazila', 'Upazila HQ', H), ('hq_union', 'Union HQ', H),
    ('rd_national', 'National highway', R), ('rd_regional', 'Regional highway', R), ('rd_zila', 'Zila road', R),
    ('rd_upz_p', 'Upazila road, pucca', R), ('rd_upz_k', 'Upazila road, katcha', R),
    ('rd_un_p', 'Union road, pucca', R), ('rd_un_k', 'Union road, katcha', R),
    ('rd_va_p', 'Village road A, pucca', R), ('rd_va_k', 'Village road A, katcha', R),
    ('rd_vb_p', 'Village road B, pucca', R), ('rd_vb_k', 'Village road B, katcha', R),
    ('railway', 'Railway', R), ('embankment', 'Embankment', R),
    ('forest', 'Forest', N), ('hill', 'Hill', N), ('river_wide', 'Wide river', N), ('river_small', 'Small river / khal', N), ('waterbody', 'Water body', N),
    ('char', 'Char (sandbar)', N),
    ('growth', 'Growth centre', S), ('market', 'Rural market', S), ('police', 'Police station', S),
    ('uhc', 'Upazila health complex', S), ('fwc', 'Family welfare centre', S), ('clinic', 'Community clinic', S),
    ('post', 'Post office', S), ('college', 'College', S), ('high', 'High school', S), ('primary', 'Primary school', S),
    ('school', 'School (type not marked)', S), ('madrasa', 'Madrasa', S), ('mosque', 'Mosque', S),
    ('ashrayan', 'Ashrayan / Abasan', S), ('settlement', 'Settlement', S),
    ('lbl_union', 'Union names', 'Labels'), ('lbl_upazila', 'Upazila name', 'Labels'), ('lbl_place', 'Bazar & place names', 'Labels'),
]
ROAD = {'national': 'rd_national', 'regional': 'rd_regional', 'zila': 'rd_zila'}
SURF = {'upazila': 'upz', 'union': 'un', 'village_a': 'va', 'village_b': 'vb'}
BOUND = {'international': 'b_international', 'union': 'b_union', 'municipal': 'b_municipal', 'unknown': 'b_union',
         'upazila': 'b_upazila', 'district': 'b_upazila', 'division': 'b_upazila', 'upazila_or_higher': 'b_upazila'}
POINT = {'primary_school': 'primary', 'high_school': 'high', 'madrasa': 'madrasa', 'college': 'college', 'mosque': 'mosque',
         'community_clinic': 'clinic', 'upazila_health_complex': 'uhc', 'family_welfare_centre': 'fwc',
         'police_station': 'police', 'post_office': 'post', 'rural_market': 'market', 'growth_centre': 'growth',
         'ashrayan_or_other': 'ashrayan', 'union_hq': 'hq_union', 'upazila_hq': 'hq_upazila', 'district_hq': 'hq_district',
         'education_unspecified': 'school'}
LINES = {'roads': None, 'boundaries': None, 'rivers': 'river_small', 'railways': 'railway', 'embankments': 'embankment'}
AREAS = {'settlements': 'settlement', 'rivers_wide': 'river_wide', 'waterbodies': 'waterbody', 'chars': 'char'}
NOT_A_NAME = re.compile(r"^(UPAZILA|DISTRICT|DIVISION|THANA|ZILA|To\s|From\s|INDIA|MYANMAR|BAY OF|LEGEND|SCALE|NORTH)\b|kilomet|[°\"=]|\bmet(er|re)s?\b|\bmiles?\b|^(upazila|district)\s*:", re.I)
ALIAS = {'chattogram': 'chittagong', 'cumilla': 'comilla'}


def nice(s):
    s = re.sub(r'[-_ ]s$', ' Sadar', str(s).strip(), flags=re.I)
    s = s.replace('daksin', 'dakshin').replace('_', ' ').lower()
    return re.sub(r"(^|[\s.(-])([a-z])", lambda m: m.group(1) + m.group(2).upper(), s)


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', str(s).lower()).strip('-')


def ll5(geom):
    return [[round(x, 5), round(y, 5)] for x, y in geom.coords]


def traced_areas(path, doc, skip):
    """Some sheets keep wide rivers, settlements and chars in a raster layer ('Image').  Render that layer
    alone and trace its flat colours into polygons (page coordinates).  `skip` = classes already vector."""
    keys = {k for k, v in P.oc_resources(doc, doc[0]).items() if v[1].lower().startswith('image')}
    if not keys:
        return []
    Z = 3                                                          # pixels per point, about 12 m at 1:100,000
    page = P.layer_doc(path, keys)[0]
    pm = page.get_pixmap(matrix=pymupdf.Matrix(Z, Z), alpha=False)
    a = np.frombuffer(pm.samples, np.uint8).reshape(pm.height, pm.width, 3).astype(np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    masks = {'river_wide': (r < 190) & (g > 225) & (b > 235),
             'settlement': (r > 235) & (g > 190) & (g < 240) & (b > 175) & (b < 230) & (r - b > 22),
             'char': (abs(r - g) < 6) & (abs(g - b) < 6) & (r > 198) & (r < 222),
             # forest and hills are pictured as crowds of little tree / hill symbols
             'forest': (g > 140) & (r < 120) & (b < 90),
             'hill': (abs(r - g) < 4) & (abs(g - b) < 4) & (r > 146) & (r < 161)}
    m = page.derotation_matrix * ~page.transformation_matrix         # pixmap points -> PDF coordinates
    out = []
    for cls, mask in masks.items():
        if cls in skip or mask.sum() < 400:
            continue
        mask = mask.astype(np.uint8)
        if cls in ('forest', 'hill'):                              # merge the symbols of a crowd into one area
            disc = lambda pt: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * pt * Z + 1,) * 2)
            mask = cv2.erode(cv2.dilate(mask, disc(5)), disc(3))
        else:
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        cont, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        if hier is None:
            continue

        def ring(c):
            q = cv2.approxPolyDP(c, 1.2, True)[:, 0].astype(float) / Z
            x, y = q[:, 0], q[:, 1]
            return np.c_[m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f]

        for i, c in enumerate(cont):
            if hier[0][i][3] >= 0 or cv2.contourArea(c) < (150 if cls in ('forest', 'hill') else 4) * Z * Z:   # hole or speck
                continue
            holes, j = [], hier[0][i][2]
            while j >= 0:
                if cv2.contourArea(cont[j]) >= 4 * Z * Z and len(q := ring(cont[j])) >= 3:
                    holes.append(q)
                j = hier[0][j][0]
            shell = ring(c)
            if len(shell) >= 3:
                out.append((cls, shapely.make_valid(shapely.Polygon(shell, holes))))
    return out


def inset_box(doc):
    """A few sheets (Sundarbans) draw a small index map inside the frame.  It carries its own, much smaller,
    scale: return the box around it (PDF coordinates) so it is not read as real geography."""
    page = doc[0]
    scales = []
    for blk in page.get_text('dict')['blocks']:
        for line in blk.get('lines', []):
            hit = re.search(r'R\.?\s*F\.?\s*1\s*:\s*([\d,]+)', ''.join(sp['text'] for sp in line['spans']))
            if hit:
                x0, y0, x1, y1 = line['bbox']
                scales.append((int(hit.group(1).replace(',', '')), pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)))
    if len(scales) < 2:
        return None
    at = max(scales, key=lambda s: s[0])[1]
    boxes = [d['rect'] for d in page.get_drawings() if d['type'] != 'f' and d['rect'].contains(at)
             and 0.02 < d['rect'].get_area() / page.rect.get_area() < 0.4 and len(d['items']) <= 6]
    if not boxes:
        return None
    r = min(boxes, key=lambda b: b.get_area()) * ~page.transformation_matrix
    return box(r.x0, r.y0, r.x1, r.y1).buffer(1.5, join_style=2)


def build(job):
    src, ident, info, poly, method, root, outdir = job
    rep = dict(id=ident, src=src, warnings=[])
    try:
        doc = pymupdf.open(os.path.join(root, src))
        G, out, texts, stats = E.extract(doc)
        labels = E.assemble_labels(G, texts)
        m_per_pt = abs(G.info['scale_x'])
        feats = []
        inset = inset_box(doc)
        if inset is not None:
            rep['inset'] = True
            for cls, items in out.items():
                if cls in ('points', 'labels'):
                    out[cls] = [(g, a) for g, a in items if not inset.contains(g)]
                else:
                    out[cls] = [(d, a) for d, a in ((shapely.make_valid(g).difference(inset), a) for g, a in items) if not d.is_empty]
            labels = [l for l in labels if not inset.contains(Point(l['x'], l['y']))]

        def add(kind, geometry, **p):
            feats.append({'type': 'Feature', 'properties': dict(p, k=kind), 'geometry': geometry})

        # ---- page geometry -> WGS84 (lines smoothed by 0.22 pt first: the PDF stores coordinates in 0.24 pt steps)
        lines, areas = [], []
        for cls, items in out.items():
            for g, a in items:
                if cls not in LINES and cls not in AREAS:
                    continue
                if cls == 'roads':
                    c = ROAD.get(a['rclass']) or 'rd_%s_%s' % (SURF[a['rclass']], a['surface'][0])
                elif cls == 'boundaries':
                    c = BOUND[a['btype']]
                else:
                    c = LINES.get(cls) or AREAS[cls]
                g = g.intersection(G.frame_box) if g.is_valid else shapely.make_valid(g).intersection(G.frame_box)
                for part in shapely.get_parts(g):
                    if cls in LINES and part.geom_type == 'LineString' and part.length > 0.3:
                        lines.append((c, G.to_wgs84(part.simplify(0.22))))
                    elif cls in AREAS and part.geom_type == 'Polygon' and part.area > 0.05:
                        areas.append((c, G.to_wgs84(part.simplify(0.08))))

        found = {c for c, _ in areas}
        traced = traced_areas(os.path.join(root, src), doc, found)
        for c, g in traced:
            g = g.intersection(G.frame_box)
            if inset is not None:
                g = g.difference(inset)
            for part in shapely.get_parts(g):
                if part.geom_type == 'Polygon' and part.area > 0.3:
                    areas.append((c, G.to_wgs84(part)))
        rep['traced'] = sorted({c for c, _ in traced})

        # ---- the upazila outline: shades the surroundings and clips away strays.  Only an outline closed from the
        # sheet's own boundary lines is trusted; a reference outline can be a kilometre off and would cut real data.
        inside = None
        if poly is not None and method == 'own boundary':
            keep = poly.buffer(0.006, quad_segs=2)                     # ~650 m
            shapely.prepare(keep)
            total = sum(g.length for c, g in lines if c.startswith('rd_'))
            held = sum(g.intersection(keep).length for c, g in lines if c.startswith('rd_'))
            rep['roads_inside'] = round(held / total, 3) if total else None
            if total and held / total < 0.97:
                rep['warnings'].append('outline cuts %.0f%% of roads: not used' % (100 - 100 * held / total))
            else:
                inside = poly
        if inside is not None:
            def clip(items, kind):
                res = []
                for c, g in items:
                    if keep.contains(g):
                        res.append((c, g)); continue
                    part = shapely.make_valid(g).intersection(keep)
                    res += [(c, q) for q in shapely.get_parts(part) if q.geom_type == kind]
                return res
            lines, areas = clip(lines, 'LineString'), clip(areas, 'Polygon')
        for c, g in lines:
            if len(g.coords) > 1:
                add('line', {'type': 'LineString', 'coordinates': ll5(g)}, c=c)
        for c, g in areas:
            add('area', {'type': 'Polygon', 'coordinates': [ll5(r) for r in [g.exterior, *g.interiors]]}, c=c)

        # ---- symbols
        points = []
        for g, a in out['points']:
            c = POINT.get(a['fclass'])
            if not c or not G.frame_box.contains(g):
                continue
            w = G.to_wgs84(g)
            if inside is not None and not keep.contains(w):
                continue
            points.append((c, g.x, g.y, w))
            add('point', {'type': 'Point', 'coordinates': [round(w.x, 5), round(w.y, 5)]}, c=c)

        # ---- names
        # names must sit on the upazila: inside its outline, else among its symbols (keeps titles and legends out)
        if inside is not None:
            near_up = inside.buffer(400 / 111000.0)
        else:
            near_up = shapely.MultiPoint([p[3] for p in points]).convex_hull.buffer(0.02) if len(points) > 2 else None
        names = []
        for l in labels:
            t = re.sub(r'\s+', ' ', l['text']).strip()
            if abs(l['angle']) >= 2 or len(t) > 40 or len(re.findall(r'[A-Za-z]', t)) < 2 or NOT_A_NAME.search(t):
                continue
            w = G.to_wgs84(Point(l['x'], l['y']))
            if near_up is not None and not near_up.contains(w):
                continue
            names.append(dict(l, text=t, wgs=w, cy=l['y']))
        n_hq = sum(c == 'hq_union' for c, *_ in points)
        sizes = collections.Counter(round(l['size'], 1) for l in names if not l['blue'])
        usize = None
        for s in sorted(sizes, reverse=True):
            # union names: the largest lettering used about as often as there are unions
            n = sum(v for k, v in sizes.items() if abs(k - s) <= 0.3)
            if n >= max(3, 0.5 * n_hq) and n <= (2.5 * n_hq + 4 if n_hq else 25):
                usize = s
                break
        if usize is None:
            rep['warnings'].append('union names not told apart from place names')

        def anchor(l, want, reach):
            near = [(math.hypot(max(l['x0'] - x, 0, x - l['x1']), l['cy'] - y), y, w) for c, x, y, w in points if c in want]
            best = min(near, key=lambda b: b[0], default=None)
            return best if best and best[0] < reach else None

        def label(c, l, want, reach=14):
            hit = anchor(l, want, reach)
            if hit:
                _, y, w = hit
                side = 'bottom' if l['cy'] > y else 'top'                  # page y grows upwards
                add('label', {'type': 'Point', 'coordinates': [round(w.x, 5), round(w.y, 5)]}, c=c, t=l['text'], anchored=1, anchor=side)
            else:
                add('label', {'type': 'Point', 'coordinates': [round(l['wgs'].x, 5), round(l['wgs'].y, 5)]}, c=c, t=l['text'],
                    anchored=0, anchor='center')

        # the upazila's own name: blue lettering at the headquarters, else the sheet's file name
        hq = next(((x, y, w) for c, x, y, w in points if c == 'hq_upazila'), None) \
            or next(((x, y, w) for c, x, y, w in points if c == 'hq_district'), None)
        blue = [l for l in names if l['blue']]
        title = None
        if hq and blue:
            best = min(blue, key=lambda l: math.hypot(l['x'] - hq[0], l['y'] - hq[1]))
            if math.hypot(best['x'] - hq[0], best['y'] - hq[1]) < 60:
                title = best
        if title:
            label('lbl_upazila', title, ('hq_upazila', 'hq_district'), 60)
        else:
            w = hq[2] if hq else (inside or shapely.MultiPoint([p[3] for p in points] or [G.to_wgs84(G.frame_box.centroid)])).representative_point()
            add('label', {'type': 'Point', 'coordinates': [round(w.x, 5), round(w.y, 5)]}, c='lbl_upazila', t=info['name'],
                anchored=int(bool(hq)), anchor='bottom' if hq else 'center')
        for l in names:
            if l['blue'] or l['text'].replace(' ', '').isdigit():
                continue
            if usize is not None and abs(l['size'] - usize) <= 0.3:
                label('lbl_union', l, ('hq_union',))
            elif usize is None or l['size'] < usize:
                label('lbl_place', l, ('market', 'growth'))

        # ---- the upazila itself and everything around it
        if inside is not None:
            shape = shapely.make_valid(inside.simplify(0.00005))
            parts = [p for p in shapely.get_parts(shape) if p.geom_type == 'Polygon']
            x0, y0, x1, y1 = shape.bounds
            outside = box(x0 - 3, y0 - 3, x1 + 3, y1 + 3).difference(shapely.union_all(parts))
            for c, gs in (('inside', parts), ('outside', shapely.get_parts(outside))):
                for g in gs:
                    add('area', {'type': 'Polygon', 'coordinates': [ll5(r) for r in [g.exterior, *g.interiors]]}, c=c)
            bounds = list(shape.bounds)
        else:
            w = G.to_wgs84(G.frame_box).bounds
            xs = [p[3].x for p in points] + [c for _, g in lines for c in (g.bounds[0], g.bounds[2])]
            ys = [p[3].y for p in points] + [c for _, g in lines for c in (g.bounds[1], g.bounds[3])]
            bounds = [min(xs), min(ys), max(xs), max(ys)] if xs else list(w)
        bounds = [round(v, 5) for v in bounds]

        count = collections.Counter(f['properties']['c'] for f in feats)
        classes = [dict(key=k, label=lab, group=g) for k, lab, g in ROWS if count.get(k)]
        notes = []
        if traced:
            what = [w for c, w in (('river_wide', 'wide rivers'), ('settlement', 'settlement areas'), ('char', 'sandbars'),
                                   ('forest', 'forest'), ('hill', 'hills')) if c in rep['traced']]
            listed = what[0] if len(what) == 1 else ', '.join(what[:-1]) + ' and ' + what[-1]
            notes.append('Traced from a picture on this sheet, so edges are rougher: %s.' % listed)
        if not count.get('settlement'):
            notes.append('No settlement areas could be read from this sheet.')
        if not any(k.startswith('rd_') for k in count):
            notes.append('This sheet stores its roads as a picture, so they are not shown.')
        if inside is None:
            notes.append('The boundary on this sheet does not close into one outline, so the upazila is not shaded.')
        data = dict(info, id=ident, bounds=bounds, scale=int(round(m_per_pt * 72 / 0.0254, -3)),
                    outline=None if inside is None else method, notes=notes, classes=classes,
                    data={'type': 'FeatureCollection', 'features': feats})
        path = os.path.join(outdir, ident + '.json.gz')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(gzip.compress(json.dumps(data, separators=(',', ':')).encode(), 9, mtime=0))
        rep['unclassified'] = dict(stats.most_common(6))
        rep.update(ok=True, kb=os.path.getsize(path) // 1024, counts=dict(count), bounds=bounds)
    except Exception:
        rep.update(ok=False, error=traceback.format_exc()[-600:])
    return rep


def jobs(root, partition, outdir):
    part, _ = pickle.load(open(partition, 'rb'))
    part = part.to_crs(4326)
    by_src = {os.path.dirname(str(r.src)): (shapely.make_valid(r.geometry), r.method) for r in part.itertuples()}
    q = pd.read_csv(os.path.join(REPO, 'data', 'qa_maps.csv'))
    seen = set()
    for r in q[q.map_type == 'general'].itertuples():
        info = dict(name=nice(r.upazila), district=nice(ALIAS.get(str(r.district).lower(), r.district)), division=nice(r.division))
        ident = '/'.join(slug(x) for x in (info['division'], info['district'], info['name']))
        while ident in seen:
            ident += '-2'
        seen.add(ident)
        poly, method = by_src.get(os.path.dirname(r.src), (None, None))
        yield (r.src, ident, info, poly, method, root, outdir)


def main():
    root, partition, outdir = sys.argv[1:4]
    only = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
    todo = [j for j in jobs(root, partition, outdir) if not only or re.search(only, j[1])]
    with mp.Pool() as pool:
        reps = pool.map(build, todo, chunksize=2)
    os.makedirs(outdir, exist_ok=True)
    json.dump(reps, open(os.path.join(outdir, 'report.json'), 'w'), indent=1)
    good = {r['id'] for r in reps if r['ok']}
    lst = [dict(id=j[1], **j[2]) for j in todo if j[1] in good]
    lst.sort(key=lambda u: (u['division'], u['district'], u['name']))
    json.dump(lst, open(os.path.join(outdir, 'upazilas.json'), 'w'), separators=(',', ':'))
    print('built %d of %d' % (len(good), len(todo)))
    for r in reps:
        if not r['ok']:
            print('FAILED', r['src'], r['error'].strip().splitlines()[-1])
    print(collections.Counter(re.sub(r'\(.*?\)', '', w) for r in reps for w in r['warnings']))


if __name__ == '__main__':
    main()

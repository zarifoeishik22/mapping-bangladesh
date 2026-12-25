"""Turn the classified layers.svg of an upazila into map.json for the zoomable (MapLibre) viewer.

    python build_upazila_vector.py web/dhamrai

Geometry, colours and symbol shapes all come from the PDF's own drawing (via layers.svg):
  lines    roads (dashed ones stitched back into continuous lines), boundaries, small rivers
  areas    settlements, wide rivers, the upazila itself and the mask around it
  points   one per map symbol, with the symbol's own glyph artwork as the icon
  labels   union, bazar and place names, anchored to their symbol where there is one
Text outside the upazila (neighbouring upazila names, "To ..." road destinations) is dropped.
"""
import sys, os, re, json, math, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lxml import etree
from shapely.geometry import LineString, Polygon, Point, box, shape
from shapely.ops import unary_union
import shapely
import lged_legend as LG
from extract_map import stitch

NS, XL = 'http://www.w3.org/2000/svg', 'http://www.w3.org/1999/xlink'
HREF = '{%s}href' % XL
DASHED = {'rd_va_p', 'rd_va_k', 'rd_vb_p', 'rd_vb_k'}
OUTSIDE = re.compile(r'^(UPAZILA\b|DISTRICT\b|DIVISION\b|THANA\b|To\s|From\s)', re.I)
TOKEN = re.compile(r'([MLHVCQZ])([^MLHVCQZ]*)')


def subpaths(d, H):
    """MuPDF path data (absolute M L H V C Q Z) -> list of rings/lines in SVG page coordinates (y down)."""
    out, cur, x, y = [], [], 0.0, 0.0
    for cmd, args in TOKEN.findall(d):
        v = [float(a) for a in re.findall(r'-?\d*\.?\d+', args)]
        if cmd == 'M':
            if len(cur) > 1: out.append(cur)
            x, y = v[0], v[1]; cur = [(x, H - y)]
            for i in range(2, len(v) - 1, 2):
                x, y = v[i], v[i + 1]; cur.append((x, H - y))
        elif cmd in 'LCQ':
            for i in range(0, len(v) - 1, 2):
                x, y = v[i], v[i + 1]; cur.append((x, H - y))
        elif cmd == 'H':
            for a in v: x = a; cur.append((x, H - y))
        elif cmd == 'V':
            for a in v: y = a; cur.append((x, H - y))
        elif cmd == 'Z' and cur:
            cur.append(cur[0])
    if len(cur) > 1: out.append(cur)
    return out


def matrix(e):
    return [float(a) for a in re.match(r'matrix\(([^)]*)\)', e.get('transform')).group(1).split(',')]


def main(outdir):
    meta = json.load(open(os.path.join(outdir, 'meta.json')))
    unions = json.load(open(os.path.join(outdir, 'unions.geojson')))
    root = etree.parse(os.path.join(outdir, 'layers.svg')).getroot()
    H = meta['page'][1]
    G = meta['georef']
    fx0, fy0, fx1, fy1 = meta['frame']
    frame = box(fx0, fy0, fx1, fy1)
    poly = lambda c, x, y: c[0] + c[1] * x + c[2] * y + c[3] * x * x + c[4] * x * y + c[5] * y * y
    ll = lambda x, y: [round(poly(G['fwd_lon'], x, y), 6), round(poly(G['fwd_lat'], x, y), 6)]
    to_svg = lambda lon, lat: (poly(G['inv_x'], lon, lat), poly(G['inv_y'], lon, lat))
    upazila = unary_union([shape(f['geometry']) for f in unions['features']])
    upazila = shapely.transform(upazila, lambda a: [to_svg(*p) for p in a])

    defs = {e.get('id'): e for e in root.find('{%s}defs' % NS).iter() if isinstance(e.tag, str) and e.get('id')}
    elements = [e for e in root.find(".//{%s}g[@id='map']" % NS).iter()
                if isinstance(e.tag, str) and e.get('data-c')]

    feats, colours = [], {}

    def add(kind, geom, **props):
        feats.append({'type': 'Feature', 'properties': dict(props, k=kind), 'geometry': geom})

    def add_lines(c, pts):
        g = LineString(pts).intersection(frame)
        for part in shapely.get_parts(g):
            if part.geom_type == 'LineString' and part.length > 0.3:
                part = part.simplify(0.22)          # smooths the PDF's 0.24 pt coordinate stair-steps (~8 m)
                add('line', {'type': 'LineString', 'coordinates': [ll(*p) for p in part.coords]}, c=c)

    def add_area(c, rings):
        acc = None
        for r in rings:                       # even-odd fill
            if len(r) < 4: continue
            p = shapely.make_valid(Polygon(r))
            acc = p if acc is None else acc.symmetric_difference(p)
        if acc is None: return
        for part in shapely.get_parts(acc.intersection(frame)):
            if part.geom_type == 'Polygon' and part.area > 0.05:
                part = part.simplify(0.08)
                add('area', {'type': 'Polygon', 'coordinates': [[ll(*p) for p in r.coords]
                    for r in [part.exterior, *part.interiors]]}, c=c)

    # ---- lines and areas
    dashes, boundary_black = collections.defaultdict(list), collections.defaultdict(list)
    boundary_halo = collections.defaultdict(list)
    for i, e in enumerate(elements):
        c = e.get('data-c')
        if e.tag != '{%s}path' % NS:
            continue
        stroke, fill = e.get('stroke'), e.get('fill')
        sp = subpaths(e.get('d'), H)
        if c == 'settlement':
            if not stroke: add_area(c, sp)
        elif c == 'river_wide':
            add_area(c, sp)
        elif c.startswith('b_'):
            if stroke == '#ffffbe':
                boundary_halo[c] += sp
            else:
                boundary_black[c] += [(i, s) for s in sp]
        elif c.startswith('rd_') or c == 'river_small':
            colours.setdefault(c, collections.Counter())[stroke] += 1
            if c in DASHED:
                dashes[c] += [(i, s) for s in sp]
            else:
                for s in sp: add_lines(c, s)
    for c, items in dashes.items():
        for ch in stitch(items, 3.0):
            add_lines(c, ch)
    # boundaries: the glow under the dashes is a continuous line; stitch any dashes it does not cover
    for c in set(boundary_halo) | set(boundary_black):
        halos = boundary_halo.get(c, [])
        for s in halos: add_lines(c, s)
        cover = unary_union([LineString(s) for s in halos]).buffer(1.0) if halos else Polygon()
        rest = [(i, s) for i, s in boundary_black.get(c, []) if not cover.covers(LineString(s))]
        for ch in stitch(rest, 4.0):
            add_lines(c, ch)

    # ---- point symbols
    size_of = {}
    for table in LG.SYMBOLS.values():
        for chars, cls in table.items():
            size_of[cls] = len(chars)
    icons, points = {}, []
    i = 0
    while i < len(elements):
        e = elements[i]
        c = e.get('data-c')
        if e.tag != '{%s}use' % NS or c.startswith('lbl_'):
            i += 1; continue
        stack = elements[i:i + size_of.get(c, 1)]
        i += len(stack)
        glyphs, xs, ys = [], [], []
        for u in stack:
            a, _, _, d, ex, fy = matrix(u)
            path = defs[u.get(HREF)[1:]]
            path = path if path.tag == '{%s}path' % NS else path.find('{%s}path' % NS)
            n = [float(v) for v in re.findall(r'-?\d*\.?\d+', path.get('d'))]
            for s in subpaths(path.get('d'), 0):
                for px, py in s:
                    xs.append(a * px + ex); ys.append(d * -py + fy)
            glyphs.append((path.get('d'), a, d, ex, fy, u.get('fill') or '#000000'))
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        if not frame.contains(Point(cx, cy)):
            continue
        if c not in icons:
            w, h = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
            body = ''.join('<path d="%s" transform="matrix(%.4f 0 0 %.4f %.4f %.4f)" fill="%s"/>'
                           % (dd, a, d, ex - cx, fy - cy, fill) for dd, a, d, ex, fy, fill in glyphs)
            icons[c] = dict(w=round(w, 2), h=round(h, 2), svg=(
                '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="%.3f %.3f %.3f %.3f">%s</svg>'
                % (math.ceil(w * 8), math.ceil(h * 8), -w / 2, -h / 2, w, h, body)))
        points.append((c, cx, cy))
        add('point', {'type': 'Point', 'coordinates': ll(cx, cy)}, c=c)

    # ---- names: glyphs -> strings
    runs, run = [], None
    for u in elements:
        c = u.get('data-c')
        if not c.startswith('lbl_'):
            continue
        a, _, _, d, ex, fy = matrix(u)
        path = defs[u.get(HREF)[1:]]
        path = path if path.tag == '{%s}path' % NS else path.find('{%s}path' % NS)
        px = [p[0] for s in subpaths(path.get('d') or '', 0) for p in s]
        left = ex + a * min(px) if px else ex
        right = ex + a * max(px) if px else ex + a * 0.28
        ch = u.get('data-text') or ''
        if run and abs(run['y'] - fy) < 0.6 and abs(run['size'] - a) < 0.1 and -a * 0.3 < left - run['right'] < a * 0.9:
            if left - run['right'] > a * 0.22 and not run['text'].endswith(' '):
                run['text'] += ' '
            run['text'] += ch; run['right'] = max(run['right'], right)
        else:
            run = dict(text=ch, y=fy, size=a, left=left, right=right, c=c, fill=u.get('fill'))
            runs.append(run)

    dropped, kept = [], []
    for r in runs:
        t = re.sub(r'\s+', ' ', r['text']).strip()
        cx, cy = (r['left'] + r['right']) / 2, r['y'] - r['size'] * 0.35
        if not t:
            continue
        if OUTSIDE.match(t) or upazila.distance(Point(cx, cy)) > 12:
            dropped.append(t); continue
        cls = 'lbl_upazila' if r['fill'] == '#0000ff' else ('lbl_union' if r['c'] == 'lbl_union' else 'lbl_place')
        # anchor the name to the symbol it belongs to, so the two stay together at every zoom
        want = {'lbl_union': ('hq_union',), 'lbl_upazila': ('hq_upazila',), 'lbl_place': ('market', 'growth')}[cls]
        near = [(math.hypot(max(r['left'] - x, 0, x - r['right']), cy - y), x, y) for c, x, y in points if c in want]
        best = min(near, default=None)
        if best and best[0] < 14:
            _, x, y = best
            add('label', {'type': 'Point', 'coordinates': ll(x, y)}, c=cls, t=t, anchored=1,
                anchor='bottom' if cy < y else 'top')
        else:
            add('label', {'type': 'Point', 'coordinates': ll(cx, cy)}, c=cls, t=t, anchored=0, anchor='center')
        kept.append(t)

    # the upazila as one shape (tint) and everything around it (mask), from the union polygons
    U = [shape(f['geometry']) for f in unions['features']]
    inside = unary_union([g.buffer(0.0015) for g in U]).buffer(-0.0015)        # closes slivers up to ~300 m
    parts = [Polygon(g.exterior) for g in shapely.get_parts(inside)]
    inside = unary_union(parts).simplify(0.00005)
    w, s_, e, n_ = inside.bounds
    for c, g in (('inside', inside), ('outside', box(w - 3, s_ - 3, e + 3, n_ + 3).difference(inside))):
        for part in shapely.get_parts(g):
            add('area', {'type': 'Polygon', 'coordinates': [[[round(x, 6), round(y, 6)] for x, y in r.coords]
                for r in [part.exterior, *part.interiors]]}, c=c)

    lon = [p[0] for f in unions['features'] for p in shapely.get_coordinates(shape(f['geometry']))]
    lat = [p[1] for f in unions['features'] for p in shapely.get_coordinates(shape(f['geometry']))]
    classes = [c for c in meta['classes'] if c['group'] != 'Labels']
    for k, label in (('lbl_union', 'Union names'), ('lbl_upazila', 'Upazila name'), ('lbl_place', 'Bazar, hat & place names')):
        if any(f['properties'].get('c') == k for f in feats):
            classes.append(dict(key=k, label=label, group='Labels'))
    out = dict(bounds=[min(lon), min(lat), max(lon), max(lat)],
               classes=[{k: c[k] for k in ('key', 'label', 'group')} for c in classes],
               colours={c: v.most_common(1)[0][0] for c, v in colours.items()},
               icons=icons, data={'type': 'FeatureCollection', 'features': feats})
    path = os.path.join(outdir, 'map.json')
    json.dump(out, open(path, 'w'), separators=(',', ':'))
    n = collections.Counter((f['properties']['k'], f['properties']['c']) for f in feats)
    print('map.json', os.path.getsize(path) // 1024, 'KB')
    for k, v in sorted(n.items()): print('  ', k, v)
    print('colours', out['colours'])
    print('names kept', len(kept), ':', '; '.join(kept))
    print('dropped', len(dropped), ':', '; '.join(dropped))


if __name__ == '__main__':
    main(sys.argv[1])

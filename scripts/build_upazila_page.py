"""Build the layered, georeferenced map page data for one LGED upazila GeoPDF.

    python build_upazila_page.py map.pdf OUTDIR [--svg-only]

OUTDIR gets:
  layers.svg     the map itself: one <g> per ArcMap layer (original styling, text as paths) with every element
                 tagged data-c="<legend class>"; the legend swatches live in <defs> as <g id="sw_<class>">.
                 Frame, title, legend box, graticule, north arrow and scale bar are NOT in the map.
  meta.json      legend classes (label, group, swatch viewBox), georeference polynomials, map extent
  unions.geojson union polygons (WGS84) built from the boundary arcs, named from the map's union labels
  data.geojson   every digitised feature of the map (roads, rivers, settlements, points, labels, ...)
  source.pdf     the original PDF
--svg-only rebuilds layers.svg + meta.json and keeps the existing unions/data files.
"""
import sys, os, re, json, shutil, collections, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pymupdf
from lxml import etree
import pdf_layers as P
import lged_legend as LG

NS, XL = 'http://www.w3.org/2000/svg', 'http://www.w3.org/1999/xlink'
q = lambda t: '{%s}%s' % (NS, t)
HREF = '{%s}href' % XL


def _round_d(d):
    return re.sub(r'(-?\d*\.\d{2})\d+', r'\1', d)


def leaves(g):
    for e in g.iter():
        if isinstance(e.tag, str) and e.tag in (q('path'), q('use')):
            yield e


def matrix(e):
    m = re.match(r'matrix\(([^)]*)\)', e.get('transform') or '')
    return [float(a) for a in m.group(1).split(',')] if m else None


def path_bbox(e, H):
    X, Y, x, y = [], [], 0.0, 0.0
    for cmd, args in re.findall(r'([MLHVCQZ])([^MLHVCQZ]*)', e.get('d') or ''):
        v = [float(a) for a in re.findall(r'-?\d*\.?\d+', args)]
        if cmd in 'MLCQ':
            for i in range(0, len(v) - 1, 2):
                x, y = v[i], v[i + 1]; X.append(x); Y.append(y)
        elif cmd == 'H':
            for a in v: x = a; X.append(x); Y.append(y)
        elif cmd == 'V':
            for a in v: y = a; X.append(x); Y.append(y)
    return (min(X), H - max(Y), max(X), H - min(Y)) if X else None


def build_layers(src, oc, drop):
    """Per-layer SVGs from MuPDF merged into one document with one <g id="L_OCn"> per layer."""
    root = etree.Element(q('svg'), nsmap={None: NS, 'xlink': XL})
    defs = etree.SubElement(root, q('defs'))
    doc = pymupdf.open(src)
    stream = b''.join(doc.xref_stream(x) for x in doc[0].get_contents())
    first = {m.group(1).decode(): m.start() for m in reversed(list(re.finditer(rb'/OC\s*/(\w+)\s+BDC', stream)))}
    keys = sorted(oc, key=lambda k: first.get(k, 1e12))
    sizes = {}
    for k in keys:
        if k in drop:
            continue
        s = etree.fromstring(P.layer_doc(src, {k})[0].get_svg_image(text_as_path=True).encode())
        if not root.get('viewBox'):
            root.set('viewBox', s.get('viewBox'))
        pre = k.lower() + '_'
        for e in s.iter():
            if not isinstance(e.tag, str):
                continue
            if e.get('id'):
                e.set('id', pre + e.get('id'))
            for a in list(e.attrib):
                v = e.get(a)
                if 'url(#' in v:
                    e.set(a, v.replace('url(#', 'url(#' + pre))
                elif a == HREF and v.startswith('#'):
                    e.set(a, '#' + pre + v[1:])
                elif a == 'd':
                    e.set(a, _round_d(v))
        sd = s.find(q('defs'))
        g = etree.Element(q('g'), id='L_' + k)
        for c in [c for c in s if c is not sd]:
            g.append(c)
        for e in g.iter():                       # drop ArcMap's inkscape layer labels (carry odd bytes)
            for a in list(e.attrib):
                if 'inkscape' in a:
                    del e.attrib[a]

        def prune(e):
            for c in list(e):
                if isinstance(c.tag, str) and c.tag == q('g'):
                    prune(c)
                    if len(c) == 0:
                        e.remove(c)
        prune(g)
        if len(g) == 0:
            continue
        if sd is not None:
            for c in sd:
                defs.append(c)
        root.append(g)
        sizes[k] = len(etree.tostring(g))
    return root, sizes


def prune_defs(root):
    defs = root.find(q('defs'))
    body = ''.join(etree.tostring(c).decode() for c in root if c is not defs)
    body += ''.join(etree.tostring(c).decode() for c in defs if (c.get('id') or '').startswith('sw_'))
    keep = set(re.findall(r'#([\w\-]+)', body)) | {c.get('id') for c in defs if (c.get('id') or '').startswith('sw_')}
    byid = {c.get('id'): c for c in defs if c.get('id')}
    todo = list(keep)
    while todo:
        c = byid.get(todo.pop())
        if c is None:
            continue
        for r in re.findall(r'#([\w\-]+)', etree.tostring(c).decode()):
            if r not in keep:
                keep.add(r); todo.append(r)
    for c in list(defs):
        if c.get('id') not in keep:
            defs.remove(c)


# ----------------------------------------------------------------------------- classification
def classify(root, names):
    """names: {'L_OC5': 'Adb36101', ...}.  Tags elements with data-c; returns Counter of classes."""
    cnt = collections.Counter()
    unknown = collections.Counter()

    def tag(e, c, n=1):
        e.set('data-c', c); cnt[c] += n

    for gid, name in names.items():
        g = root.find(".//%s[@id='%s']" % (q('g'), gid))
        if g is None:
            continue
        L = list(leaves(g))
        if name.startswith('Set'):
            for e in L: tag(e, 'settlement')
        elif name.startswith('Riv'):
            for e in L: tag(e, 'river_small' if e.get('stroke') else 'river_wide')
        elif name.startswith('Wat'):
            for e in L: tag(e, 'water')
        elif name.startswith('Emb'):
            for e in L: tag(e, 'embankment')
        elif name.startswith('Rail'):
            for e in L: tag(e, 'railway')
        elif name.startswith('Adb'):
            halo = lambda e: e.get('stroke') == '#ffffbe'
            for i, e in enumerate(L):
                if halo(e):                      # the glow belongs to the dashes that follow it
                    j = i + 1
                    while j < len(L) and halo(L[j]): j += 1
                    w = float(L[j].get('stroke-width')) if j < len(L) else 1.2
                else:
                    w = float(e.get('stroke-width'))
                tag(e, LG.nearest_boundary(w))
        elif name.startswith('rdl'):
            for e in L:
                tag(e, LG.nearest_road(e.get('stroke') or '#000000', float(e.get('stroke-width') or 1)))
        elif name == '<Default>':
            for e in L:
                a = abs(matrix(e)[0])
                tag(e, 'lbl_union' if a >= 10 else 'lbl_nbr' if a >= 8.5 else 'lbl_place')
        else:
            table = LG.symbol_table(name)
            if table is None:
                for e in L: tag(e, 'x_' + re.sub(r'\W+', '_', name).strip('_'))
                unknown[name] += len(L)
                continue
            keys = sorted(table, key=len, reverse=True)
            i = 0
            while i < len(L):                    # a symbol is a stack of glyphs drawn at the same spot
                m0 = matrix(L[i]); hit = None
                for key in keys:                 # longest known stack that fits here
                    seg = L[i:i + len(key)]
                    if len(seg) == len(key) and tuple(e.get('data-text') for e in seg) == key and all(
                            abs(matrix(e)[4] - m0[4]) <= 1.5 and abs(matrix(e)[5] - m0[5]) <= 1.5 for e in seg):
                        hit = key; break
                if hit is None:
                    c = 'x_%s_u%04x' % (name.split('3')[0], ord(L[i].get('data-text') or ' '))
                    unknown[(name, L[i].get('data-text'))] += 1; n = 1
                else:
                    c = table[hit]; n = len(hit)
                cnt[c] += 1
                for e in L[i:i + n]: e.set('data-c', c)
                i += n
    return cnt, unknown


# ----------------------------------------------------------------------------- legend swatches
def legend_rows(page):
    """key -> (y centre, label x0) from the printed legend text (page y-down)."""
    want = {re.sub(r'\s+', ' ', t).strip(): k for t, k, g, kind in LG.ROWS}
    rows, x0s = {}, []
    for b in page.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            t = re.sub(r'\s+', ' ', ''.join(s['text'] for s in l['spans'])).strip()
            x0, y0, x1, y1 = l['bbox']
            if t in want and x0 > page.rect.width * 0.8:
                rows[want[t]] = (y0 + y1) / 2; x0s.append(x0)
    return rows, (min(x0s) if x0s else 1054)


def build_swatches(root, legend_g, rows, lx0, H, present):
    """Copy the legend artwork of every present class into <defs><g id="sw_key">; returns {key: viewBox}."""
    defs = root.find(q('defs'))
    order = sorted(rows.items(), key=lambda kv: kv[1])
    ys = [y for _, y in order]
    band = {}
    for i, (k, y) in enumerate(order):
        lo = (ys[i - 1] + y) / 2 if i else y - 8
        hi = (y + ys[i + 1]) / 2 if i + 1 < len(ys) else y + 8
        band[k] = (max(lo, y - 8), min(hi, y + 8))
    xa, xb = lx0 - 56, lx0 - 2
    items = []
    for e in leaves(legend_g):
        if e.tag == q('path'):
            b = path_bbox(e, H)
            if not b: continue
            cx, cy, w, h = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, b[2] - b[0], b[3] - b[1]
        else:
            m = matrix(e); cx, cy, w, h = m[4] + abs(m[0]) * .35, m[5] - abs(m[0]) * .3, 0, 0
        if xa <= cx <= xb:
            items.append((e, cx, cy, w, h))
    vbs = {}
    for k in present:
        if k not in band: continue
        lo, hi = band[k]; kind = LG.KIND[k]
        sel = []
        for e, cx, cy, w, h in items:
            if not lo <= cy <= hi: continue
            if kind == 'symbol' and e.tag != q('use'): continue
            if kind == 'line' and (e.tag != q('path') or not e.get('stroke') or e.get('fill') != 'none' or h > 6): continue
            if kind == 'area' and (e.tag != q('path') or w < 8 or h > 24): continue
            sel.append(e)
        if not sel: continue
        sw = etree.SubElement(defs, q('g'), id='sw_' + k)
        for e in sel:
            c = copy.deepcopy(e)
            for a in ('data-c',):
                c.attrib.pop(a, None)
            sw.append(c)
        yc = rows[k]
        vbs[k] = [round(xa, 1), round(yc - 7, 1), round(xb - xa, 1), 14]
    return vbs


# ----------------------------------------------------------------------------- georeference
def georef_poly(G, H):
    """Quadratic polynomials SVG(x, y-down) <-> WGS84 lon/lat, fitted on a 30x30 grid over the frame."""
    import shapely
    X, Y = [a.ravel() for a in np.meshgrid(np.linspace(G.x0, G.x1_, 30), np.linspace(G.y0, G.y1_, 30))]
    ll = shapely.get_coordinates(G.to_wgs84(shapely.MultiPoint(np.c_[X, Y])))
    Sx, Sy = X, H - Y
    T = lambda x, y: np.c_[np.ones_like(x), x, y, x * x, x * y, y * y]
    A, B = T(Sx, Sy), T(ll[:, 0], ll[:, 1])
    fl, fa = (np.linalg.lstsq(A, ll[:, i], rcond=None)[0] for i in (0, 1))
    ix, iy = (np.linalg.lstsq(B, v, rcond=None)[0] for v in (Sx, Sy))
    err_m = float(np.hypot((A @ fl - ll[:, 0]) * 111320 * np.cos(np.radians(ll[:, 1].mean())),
                           (A @ fa - ll[:, 1]) * 110574).max())
    return dict(fwd_lon=fl.tolist(), fwd_lat=fa.tolist(), inv_x=ix.tolist(), inv_y=iy.tolist(), fit_err_m=err_m)


def main(src, outdir, svg_only=False):
    os.makedirs(outdir, exist_ok=True)
    doc = pymupdf.open(src)
    page = doc[0]
    H = page.rect.height
    oc = P.oc_resources(doc, page)
    layer_name = {k: v[1] for k, v in oc.items()}

    # furniture is left out of the map: graticule, north arrow + scale ('Other'), title/legend/frame ('Other 2')
    furniture = [k for k, n in layer_name.items() if n.startswith(('Graticule', 'Other'))]
    # the big 'Other*' layer holds the printed legend: build it, take the swatches from it, then drop it
    sizes = {k: len(P.layer_doc(src, {k})[0].get_svg_image(text_as_path=True)) for k in furniture if layer_name[k].startswith('Other')}
    legend_oc = max(sizes, key=sizes.get) if sizes else None
    drop = set(furniture) - {legend_oc}
    root, sizes = build_layers(src, oc, drop)

    names = {'L_' + k: layer_name[k] for k in oc if 'L_' + k in [c.get('id') for c in root] and k != legend_oc}
    cnt, unknown = classify(root, names)
    rows, lx0 = legend_rows(page)
    legend_g = root.find(".//%s[@id='L_%s']" % (q('g'), legend_oc)) if legend_oc else None
    vbs = build_swatches(root, legend_g, rows, lx0, H, [k for k in cnt if k in LG.KIND]) if legend_g is not None else {}
    if legend_g is not None:
        root.remove(legend_g)
    prune_defs(root)
    mapg = etree.Element(q('g'), id='map')          # everything that is map
    for c in [c for c in root if c.tag == q('g') and (c.get('id') or '').startswith('L_')]:
        mapg.append(c)
    root.append(mapg)
    root.set('width', root.get('viewBox').split()[2]); root.set('height', root.get('viewBox').split()[3])
    open(os.path.join(outdir, 'layers.svg'), 'wb').write(etree.tostring(root))

    classes = []
    for t, k, g, kind in LG.ROWS:
        if cnt.get(k):
            classes.append(dict(key=k, label=LG.LABEL[k], group=g, n=cnt[k], swatch=vbs.get(k)))
    for k, label, _ in LG.LABEL_ROWS:
        if cnt.get(k):
            classes.append(dict(key=k, label=label, group='Labels', n=cnt[k], swatch=None))
    for k in cnt:
        if k.startswith('x_'):
            classes.append(dict(key=k, label='Other: ' + k[2:], group='Other layers', n=cnt[k], swatch=None))

    from pyproj import Transformer  # noqa: F401  (import check so failures are early)
    import extract_map as E
    G = E.Georef(doc)
    geo = georef_poly(G, H)
    title = None
    meta_path = os.path.join(outdir, 'meta.json')
    prev = json.load(open(meta_path)) if svg_only and os.path.exists(meta_path) else {}
    meta = dict(prev)
    meta.update(source=os.path.basename(src), page=[page.rect.width, H], frame=[G.x0, H - G.y1_, G.x1_, H - G.y0],
                scale='1:100,000', m_per_pt=abs(G.info['scale_x']), crs=G.geo['proj4'], datum=G.geo['datum'],
                classes=classes, georef=geo)
    if not svg_only:
        import shapely
        from shapely.geometry import mapping
        import pdf_unions as PU
        G, feats, unnamed = PU.union_polygons(doc)
        feats.sort(key=lambda f: f['name'])
        simp = shapely.coverage_simplify([f['page'] for f in feats], 0.1)   # shared edges stay shared; ~3.5 m
        unions = {'type': 'FeatureCollection', 'features': []}
        for f, sp in zip(feats, simp):
            g = shapely.set_precision(G.to_wgs84(sp), 1e-6)
            unions['features'].append({'type': 'Feature', 'geometry': mapping(g), 'properties': dict(
                name=f['name'], area_km2=round(PU.area_km2(g), 2), union_hq_inside=f['union_hq_inside'],
                upazila_hq=f['has_upazila_hq'])})
        json.dump(unions, open(os.path.join(outdir, 'unions.geojson'), 'w'))
        _, out, _, _ = E.extract(doc)
        res = E.finish(G, out)
        data = {'type': 'FeatureCollection', 'features': []}
        counts = collections.Counter()
        for cls, items in res.items():
            for g, a in items:
                props = {'class': cls}
                props.update({k: (v if isinstance(v, (int, float, str, bool)) or v is None else str(v)) for k, v in a.items()})
                data['features'].append({'type': 'Feature', 'properties': props,
                                         'geometry': mapping(shapely.set_precision(g, 1e-7))})
                counts[cls] += 1
        json.dump(data, open(os.path.join(outdir, 'data.geojson'), 'w'))
        big = sorted(((a['size'], g.coords[0][1], a['text']) for g, a in out['labels'] if a['size'] >= 15 and len(a['text']) > 2), reverse=True)
        meta.update(title=[t for s_, y, t in sorted(big, key=lambda b: -b[1])][:3], counts=counts,
                    unions=[f['properties'] for f in unions['features']])
        shutil.copy(src, os.path.join(outdir, 'source.pdf'))
    json.dump(meta, open(meta_path, 'w'), indent=1)
    print(json.dumps(dict(svg_kb=os.path.getsize(os.path.join(outdir, 'layers.svg')) // 1024, fit_err_m=geo['fit_err_m'],
                          classes=len(classes), without_swatch=[c['key'] for c in classes if c['group'] != 'Labels' and not c['swatch']],
                          unknown={str(k): v for k, v in unknown.items()}, tagged=dict(cnt)), indent=1, default=str))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], '--svg-only' in sys.argv)

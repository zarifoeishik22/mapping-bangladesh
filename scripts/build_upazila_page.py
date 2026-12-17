"""Build the exact-look, layered, georeferenced page for one LGED upazila GeoPDF.

    python build_upazila_page.py map.pdf OUTDIR

OUTDIR gets:
  layers.svg     every ArcMap layer of the PDF as its own <g id="L_OCn"> (original styling, text as paths)
  meta.json      layer list, georeference polynomials (SVG units <-> WGS84 lon/lat), frame, union list
  unions.geojson union polygons (WGS84) built from the boundary arcs, named from the map's union labels
  data.geojson   every digitised feature of the map (roads, rivers, settlements, points, labels, ...)
  source.pdf     the original PDF
"""
import sys, os, re, json, shutil, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pymupdf, shapely
from shapely.geometry import mapping
from lxml import etree
import pdf_layers as P, extract_map as E, pdf_unions as PU

NS, XL = 'http://www.w3.org/2000/svg', 'http://www.w3.org/1999/xlink'

# ArcMap layer name prefix -> (friendly name, group, draw order); unknown layers keep their own name
FRIENDLY = [
    ('Set', 'Settlements', 'Natural & land', 10),
    ('Asp', 'Ashrayan / Abashan', 'Socio-economic', 12),
    ('Riv', 'Rivers & khals', 'Natural & land', 20),
    ('Wat', 'Water bodies', 'Natural & land', 21),
    ('Emb', 'Embankments', 'Physical infrastructure', 25),
    ('Rail', 'Railways', 'Physical infrastructure', 26),
    ('rdl', 'Roads', 'Physical infrastructure', 30),
    ('Adb', 'Administrative boundaries', 'Administrative', 40),
    ('Graticule', 'Graticule (lat/long frame)', 'Map furniture', 45),
    ('Pof', 'Police, post office, college', 'Socio-economic', 50),
    ('Dpe', 'Schools & madrasas', 'Socio-economic', 51),
    ('Rdm_cc', 'Community clinics', 'Socio-economic', 52),
    ('Sb_ws', 'Rural markets', 'Socio-economic', 53),
    ('Gc_ws', 'Growth centres', 'Socio-economic', 54),
    ('Hq_ws', 'Administrative headquarters', 'Administrative', 60),
    ('<Default>', 'Labels (place & union names)', 'Labels', 70),
]


def friendly(name, i):
    for pre, f, grp, o in FRIENDLY:
        if name.startswith(pre):
            if pre == 'rdl':
                f = 'Roads: upazila, union & village' if 'Surface' in name else 'Roads: national, regional & zila'
                o += 0 if 'Surface' in name else 1
            if pre == 'Riv':
                o += i / 100
                f = 'Rivers & khals'
            return f, grp, o
    return name, 'Map furniture', 80 + i / 100


def _round_d(d):
    return re.sub(r'(-?\d*\.\d{2})\d+', r'\1', d)


def build_svg(src, oc):
    """Per-layer SVGs from MuPDF merged into one document with one <g> per layer."""
    root = etree.Element('{%s}svg' % NS, nsmap={None: NS, 'xlink': XL})
    defs = etree.SubElement(root, '{%s}defs' % NS)
    # stack layers in the order the PDF paints them (first /OC /OCn BDC in the content stream)
    doc = pymupdf.open(src)
    stream = b''.join(doc.xref_stream(x) for x in doc[0].get_contents())
    first = {m.group(1).decode(): m.start() for m in reversed(list(re.finditer(rb'/OC\s*/(\w+)\s+BDC', stream)))}
    keys = [None] + sorted(oc, key=lambda k: first.get(k, 1e12))
    sizes = {}
    for k in keys:
        s = etree.fromstring(P.layer_doc(src, {k})[0].get_svg_image(text_as_path=True).encode())
        if not root.get('viewBox'):
            for a in ('viewBox', 'width', 'height'):
                root.set(a, s.get(a))
        pre = (k or 'base').lower() + '_'
        for e in s.iter():
            if not isinstance(e.tag, str):
                continue
            if e.get('id'):
                e.set('id', pre + e.get('id'))
            for a in list(e.attrib):
                v = e.get(a)
                if 'url(#' in v:
                    e.set(a, v.replace('url(#', 'url(#' + pre))
                elif a == '{%s}href' % XL and v.startswith('#'):
                    e.set(a, '#' + pre + v[1:])
                elif a == 'd':
                    e.set(a, _round_d(v))
        sd = s.find('{%s}defs' % NS)
        g = etree.Element('{%s}g' % NS, id='L_' + (k or 'base'))
        for c in [c for c in s if c is not sd]:
            g.append(c)

        def prune(e):
            for c in list(e):
                if isinstance(c.tag, str) and etree.QName(c).localname == 'g':
                    prune(c)
                    if len(c) == 0:
                        e.remove(c)
        prune(g)
        if len(g) == 0:
            continue
        keep = set(re.findall(r'#([\w\-]+)', etree.tostring(g).decode()))
        if sd is not None:
            grew = True
            while grew:
                grew = False
                for c in sd:
                    if c.get('id') in keep:
                        for r in re.findall(r'#([\w\-]+)', etree.tostring(c).decode()):
                            if r not in keep:
                                keep.add(r); grew = True
            for c in list(sd):
                if c.get('id') in keep:
                    defs.append(c)
        root.append(g)
        sizes[k or 'base'] = len(etree.tostring(g))
    return root, sizes


def georef_poly(G, H):
    """Quadratic polynomials SVG(x, y-down) <-> WGS84 lon/lat, fitted on a 30x30 grid over the frame."""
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


def main(src, outdir):
    os.makedirs(outdir, exist_ok=True)
    doc = pymupdf.open(src)
    page = doc[0]
    H = page.rect.height
    oc = P.oc_resources(doc, page)

    root, sizes = build_svg(src, oc)
    open(os.path.join(outdir, 'layers.svg'), 'wb').write(etree.tostring(root))

    layers = []
    for k, (xr, name) in oc.items():
        if k not in sizes:
            continue
        f, grp, o = friendly(name, int(k[2:]) if k[2:].isdigit() else 0)
        layers.append(dict(id='L_' + k, arcmap=name, name=f, group=grp, order=o, kb=sizes[k] // 1024))
    # furniture layers ('Other', 'Other 2', the data-frame layer) get names from what they hold
    for L in layers:
        if L['group'] == 'Map furniture' and L['arcmap'].startswith('Other'):
            L['name'] = 'Title, legend & frame' if L['kb'] > 50 else 'North arrow & scale'
    layers.sort(key=lambda L: L['order'])

    G, feats, unnamed = PU.union_polygons(doc)
    geo = georef_poly(G, H)
    unions = {'type': 'FeatureCollection', 'features': []}
    feats.sort(key=lambda f: f['name'])
    # topology-preserving simplification of the whole coverage (shared edges stay shared); 0.1 pt ~ 3.5 m
    simp = shapely.coverage_simplify([f['page'] for f in feats], 0.1)
    for f, sp in zip(feats, simp):
        g = shapely.set_precision(G.to_wgs84(sp), 1e-6)
        props = dict(name=f['name'], area_km2=round(PU.area_km2(g), 2), union_hq_inside=f['union_hq_inside'],
                     upazila_hq=f['has_upazila_hq'])
        unions['features'].append({'type': 'Feature', 'properties': props, 'geometry': mapping(g)})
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
    title = [t for s_, y, t in sorted(big, key=lambda b: -b[1])]
    meta = dict(title=title[:3], source=os.path.basename(src), page=[page.rect.width, H],
                frame=[G.x0, H - G.y1_, G.x1_, H - G.y0], scale='1:100,000',
                m_per_pt=abs(G.info['scale_x']), crs=G.geo['proj4'], datum=G.geo['datum'],
                layers=layers, georef=geo, counts=counts, unions=[f['properties'] for f in unions['features']])
    json.dump(meta, open(os.path.join(outdir, 'meta.json'), 'w'), indent=1)
    shutil.copy(src, os.path.join(outdir, 'source.pdf'))
    print(json.dumps(dict(svg_kb=os.path.getsize(os.path.join(outdir, 'layers.svg')) // 1024, fit_err_m=geo['fit_err_m'],
                          unions=len(feats), unnamed=len(unnamed), counts=counts), indent=1))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])

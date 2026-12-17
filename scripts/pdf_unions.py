"""Union polygons from an LGED upazila GeoPDF.

The boundary layer (Adb*) is drawn as dashed arcs that do not always meet exactly.  Faces are
recovered by buffering the arcs by R points and taking the interior holes, then each face is
grown back in small steps so that neighbours meet on the arc centreline (error <= STEP pt,
about 9 m at 1:100,000).  Faces are named from the bold union labels (one-to-one assignment,
a label sitting on a boundary goes to the nearest still-unnamed face) and checked against the
union-HQ symbols.

usage: python pdf_unions.py map.pdf out.geojson
"""
import sys, json, itertools
sys.path.insert(0, __file__.rsplit('/', 1)[0])
import numpy as np, pymupdf, shapely
from shapely.geometry import Point, mapping
from shapely.ops import unary_union
import extract_map as E

R, STEP, MIN_FACE = 1.5, 0.25, 2000.0      # page points; MIN_FACE ~ 2.5 km2 at 1:100k


def faces_from_arcs(lines):
    U = unary_union(lines)
    B = U.buffer(R, quad_segs=4)
    faces = [shapely.Polygon(i) for p in getattr(B, 'geoms', [B]) for i in p.interiors]
    faces = [f for f in faces if f.area >= MIN_FACE]
    cur = list(faces)
    claimed = unary_union(cur)
    for _ in range(int(np.ceil(R / STEP)) + 1):
        grown = [f.buffer(STEP, quad_segs=2).difference(claimed) for f in cur]
        new = []
        for i, g in enumerate(grown):
            rivals = unary_union([grown[j] for j in range(len(grown)) if j != i and grown[j].intersects(g)])
            new.append(unary_union([cur[i], g.difference(rivals)]))
        cur = new
        claimed = unary_union(cur)
    out = []
    for f in cur:
        f = shapely.make_valid(f)
        if f.geom_type != 'Polygon':            # keep the main part, drop growth crumbs
            f = max((q for q in getattr(f, 'geoms', [f]) if q.geom_type == 'Polygon'), key=lambda q: q.area)
        out.append(shapely.Polygon(f.exterior))
    return out


def assign(cost):
    """Greedy one-to-one assignment by increasing cost (labels inside a face cost 0)."""
    pairs = sorted((cost[i, j], i, j) for i in range(cost.shape[0]) for j in range(cost.shape[1]))
    ui, uj, ri, ci = set(), set(), [], []
    for c, i, j in pairs:
        if i in ui or j in uj: continue
        ui.add(i); uj.add(j); ri.append(i); ci.append(j)
    return ri, ci


def union_polygons(doc):
    G, out, texts, stats = E.extract(doc)
    lines = [g for g, a in out['boundaries']]
    faces = faces_from_arcs(lines)
    # union-name labels: the largest place-label size used inside the faces (excluding titles)
    inside = unary_union(faces)
    labs = [(a['text'], Point(g.coords[0]), a['size']) for g, a in out['labels']
            if a.get('kind') == 'place' and G.inframe(*g.coords[0])]
    sizes = sorted({s for t, p, s in labs if inside.buffer(5).contains(p)}, reverse=True)
    usize = sizes[0]
    names = [(t, p) for t, p, s in labs if s == usize and inside.buffer(15).contains(p)]
    hqs = [(a.get('name'), g) for g, a in out['points'] if a['fclass'] == 'union_hq']
    upz = [g for g, a in out['points'] if a['fclass'] == 'upazila_hq']
    cost = np.array([[f.distance(p) for f in faces] for t, p in names])
    ri, ci = assign(cost)
    feats = []
    for r, c in zip(ri, ci):
        f = faces[c]
        n_hq = sum(f.contains(g) for _, g in hqs)
        feats.append(dict(
            name=names[r][0].title(), label_dist_pt=round(float(cost[r, c]), 2), union_hq_inside=int(n_hq),
            has_upazila_hq=bool(any(f.contains(g) for g in upz)),
            page=f, wgs84=G.to_wgs84(f)))
    unnamed = [faces[c] for c in range(len(faces)) if c not in set(ci)]
    return G, feats, unnamed


def area_km2(g):
    from pyproj import Geod
    return abs(Geod(ellps='WGS84').geometry_area_perimeter(g)[0]) / 1e6


if __name__ == '__main__':
    doc = pymupdf.open(sys.argv[1])
    G, feats, unnamed = union_polygons(doc)
    fc = {'type': 'FeatureCollection', 'features': []}
    for f in sorted(feats, key=lambda f: f['name']):
        g = shapely.set_precision(f['wgs84'], 1e-6)
        props = {k: v for k, v in f.items() if k not in ('page', 'wgs84')}
        props['area_km2'] = round(area_km2(g), 2)
        fc['features'].append({'type': 'Feature', 'properties': props, 'geometry': mapping(g)})
        print('%-12s %6.2f km2  hq=%d  label_dist=%.1f' % (f['name'], props['area_km2'], f['union_hq_inside'], f['label_dist_pt']))
    print('unnamed faces:', len(unnamed))
    json.dump(fc, open(sys.argv[2], 'w'))

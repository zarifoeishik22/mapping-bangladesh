"""Union areas from the union lines on the LGED sheets.

    python build_unions.py UPAZILA_DATA PARTITION.pkl OUT.gpkg [--only TEXT]

The sheets draw union boundaries as loose lines with gaps.  Each upazila is turned into a 12 m grid; the lines are
walls.  Rooms that hold more than one union HQ are split at their narrowest openings (up to 750 m wide), so a gap
in a line is closed by the shortest bridge across it.  Rooms that still hold several HQs stay one area and carry all
their names.  Everything comes from the sheets; no outside boundary set is used.
"""
import sys, os, re, json, gzip, warnings, collections
import multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
warnings.filterwarnings('ignore')
import numpy as np, shapely, geopandas as gpd, cv2
from scipy import ndimage as ndi
from rasterio import features
from affine import Affine
import build_tiles as T

STEP, MIN_KM2 = 14.0, 0.35
HALF = (1, 2, 3, 4, 5, 7, 9, 12, 16, 21, 27)                            # half-widths tried, in cells: gaps up to 750 m
EIGHT = np.ones((3, 3), bool)


def split(room, dist, seeds, at=(0, 0)):
    """Split a room (boolean grid) that holds several seeds at its narrowest openings; yields (offset, room)."""
    ys, xs = np.nonzero(room.any(1))[0], np.nonzero(room.any(0))[0]      # work on the room's own window only
    win = slice(ys[0], ys[-1] + 1), slice(xs[0], xs[-1] + 1)
    room, dist, seeds, at = room[win], dist[win], seeds[win], (at[0] + ys[0], at[1] + xs[0])
    if ((seeds > 0) & room).sum() < 2:
        return [(at, room)]
    for half in HALF:                                                    # close wider and wider openings
        core, n = ndi.label(room & (dist > half), EIGHT)
        if n < 2:
            continue
        # a seed can sit on the wall itself: hand it to the nearest core
        near = ndi.distance_transform_edt(core == 0, return_distances=False, return_indices=True)
        held = collections.defaultdict(set)
        for y, x in zip(*np.nonzero((seeds > 0) & room)):
            held[core[near[0][y, x], near[1][y, x]]].add(seeds[y, x])
        if len(held) < 2:
            continue
        marks = np.zeros(room.shape, np.int32)
        for k, c in enumerate(held, 1):
            marks[core == c] = k
        grown = grow(marks, room, dist)
        out = []
        for k in range(1, len(held) + 1):
            part = grown == k
            out += split(part, dist, seeds, at) if part.any() else []
        return out
    return [(at, room)]


def grow(marks, room, dist):
    """Watershed: grow the marks through the room, widest places first."""
    height = (255 * (1 - np.clip(dist / max(dist[room].max(), 1), 0, 1))).astype(np.uint8)
    m = marks.copy()
    m[~room] = marks.max() + 1                                           # the walls are their own basin
    cv2.watershed(cv2.merge([height] * 3), m)
    bad = (m < 1) & room                                                 # one-pixel seams go to the nearest basin
    if bad.any():
        src = (m > 0) & (m <= marks.max()) & room
        if src.any():
            i = ndi.distance_transform_edt(~src, return_distances=False, return_indices=True)
            m[bad] = m[i[0][bad], i[1][bad]]
    m[~room] = 0
    return m


def one(job):
    ident, path, cell = job
    d = json.loads(gzip.decompress(open(path, 'rb').read()))
    F = d['data']['features']
    geo = lambda c: [shapely.geometry.shape(f['geometry']) for f in F if f['properties']['c'] == c]
    utm = lambda g: gpd.GeoSeries(g, crs=4326).to_crs(32646).values if len(g) else np.array([])
    cell = shapely.make_valid(utm([cell])[0])
    lines, hq = utm(geo('b_union') + geo('b_municipal')), utm(geo('hq_union'))
    lab = [f for f in F if f['properties']['c'] == 'lbl_union']
    at = utm([shapely.geometry.shape(f['geometry']) for f in lab])
    names = [f['properties']['t'] for f in lab]
    town = shapely.union_all(utm(geo('b_municipal'))).buffer(30) if geo('b_municipal') else shapely.Polygon()
    seat = utm(geo('hq_upazila'))
    x0, y0, x1, y1 = cell.buffer(60).bounds
    h, w = int((y1 - y0) / STEP) + 1, int((x1 - x0) / STEP) + 1
    tr = Affine(STEP, 0, x0, 0, -STEP, y1)
    ground = features.rasterize([cell.buffer(STEP * 1.5)], (h, w), transform=tr, all_touched=True).astype(bool)
    wall = ~ground
    if len(lines):
        # lines that shadow the upazila edge only make slivers there
        wall |= features.rasterize(list(lines), (h, w), transform=tr, all_touched=True).astype(bool)
    free = ground & ~wall
    dist = ndi.distance_transform_edt(np.pad(free, 1))[1:-1, 1:-1].astype(np.float32)
    # seeds: union HQs carrying their name; names without an HQ count when they stand alone
    pts = []
    for g in hq:
        near = [(g.distance(p), n) for p, n in zip(at, names)]
        n = min(near, default=(1e9, None))
        pts.append((g, n[1] if n[0] < 60 else None))
    # names set apart from their HQ: pair each with the nearest HQ still without one; the rest stand for themselves
    used = {n for _, n in pts if n}
    loose = [(p, n) for p, n in zip(at, names) if n not in used]
    pairs = sorted((pts[i][0].distance(p), i, j) for i in range(len(pts)) if not pts[i][1] for j, (p, _) in enumerate(loose))
    gone = set()
    for far, i, j in pairs:
        if far < 5000 and not pts[i][1] and j not in gone:
            pts[i] = (pts[i][0], loose[j][1]); gone.add(j)
    pts += [l for j, l in enumerate(loose) if j not in gone]
    seeds = np.zeros((h, w), np.int32)
    who = {}
    for g, n in pts:
        r, c = int((y1 - g.y) / STEP), int((g.x - x0) / STEP)
        if 0 <= r < h and 0 <= c < w and ground[r, c]:
            seeds[r, c] = len(who) + 1; who[len(who) + 1] = n
    # a seed on a wall is moved to the nearest free cell
    if (seeds > 0)[~free].any() and free.any():
        i = ndi.distance_transform_edt(~free, return_distances=False, return_indices=True)
        for r, c in zip(*np.nonzero((seeds > 0) & ~free)):
            s, seeds[r, c] = seeds[r, c], 0
            if not seeds[i[0][r, c], i[1][r, c]]:
                seeds[i[0][r, c], i[1][r, c]] = s
    rooms, n = ndi.label(free)
    windows = ndi.find_objects(rooms)
    out = np.zeros((h, w), np.int32); k = 0
    px = STEP * STEP / 1e6
    sizes = np.bincount(rooms.ravel())
    for r in range(1, n + 1):
        if sizes[r] * px < MIN_KM2:                                      # crumbs between double lines
            continue
        win = windows[r - 1]
        for (r0, c0), part in split(rooms[win] == r, dist[win], seeds[win], (win[0].start, win[1].start)):
            k += 1; out[r0:r0 + part.shape[0], c0:c0 + part.shape[1]][part] = k
    if not k:
        return ident, []
    i = ndi.distance_transform_edt(out == 0, return_distances=False, return_indices=True)
    full = np.where(ground, out[i[0], i[1]], 0).astype(np.int32)         # walls and crumbs join the nearest area
    shapes = collections.defaultdict(list)
    for g, v in features.shapes(full, mask=full > 0, transform=tr):
        shapes[int(v)].append(shapely.geometry.shape(g))
    keys = list(shapes)
    polys = np.array([shapely.union_all(shapes[v]) for v in keys])
    polys = shapely.coverage_simplify(polys, 22, simplify_boundary=False)
    rows = []
    for v, g in zip(keys, polys):
        g = shapely.make_valid(g).intersection(cell)
        g = shapely.MultiPolygon([p for p in shapely.get_parts(g) if p.geom_type == 'Polygon' and p.area > 2e4])
        if g.is_empty:
            continue
        inside = [who[s] for s in np.unique(seeds[full == v]) if s]
        named = list(dict.fromkeys(n for n in inside if n))
        edge = shapely.boundary(g)
        ring = edge.intersection(town).length / edge.length              # how much of its edge is municipal line
        rows.append(dict(upazila=ident, seeds=len(inside), names=named, geometry=g, town=ring > .5, hq=any(g.distance(q) < 50 for q in seat)))
    return ident, rows


def main():
    data, partition, out = sys.argv[1:4]
    only = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
    clips, admin, _ = T.territories(data, partition)
    todo = [(r.id, clips[r.id][0], r.geometry) for r in admin.itertuples() if not only or re.search(only, r.id)]
    with mp.Pool() as pool:
        res = pool.map(one, todo, chunksize=2)
    rows = []
    title = dict(zip(admin.id, admin.name))
    for ident, items in res:
        place = re.sub(r'\s*-?\s*\(?sadar\)?$', '', title[ident], flags=re.I)
        for r in items:
            nm = list(dict.fromkeys(T.U.nice(n) if n.upper() == n else n for n in r['names']))
            kind, name = 'union', ' + '.join(nm)
            if r['town']:                                                # ringed by the sheet's municipal line
                kind, name = 'municipality', '%s Municipality' % (place if r['hq'] or not nm else nm[0])
            elif not nm:
                kind, name = 'unnamed', 'Name not on the sheet'
            rows.append(dict(upazila=ident, name=name, kind=kind, seeds=r['seeds'], geometry=r['geometry']))
    g = gpd.GeoDataFrame(rows, crs=32646).to_crs(4326)
    g.to_file(out, driver='GPKG')
    s = g.seeds
    print('%d areas in %d upazilas | one union %d | several unions together %d (holding %d) | no HQ or name %d | %s'
          % (len(g), g.upazila.nunique(), (s == 1).sum(), (s > 1).sum(), s[s > 1].sum(), (s == 0).sum(), g.kind.value_counts().to_dict()))


if __name__ == '__main__':
    main()

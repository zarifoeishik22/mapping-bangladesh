"""One set of borders that fits together, with OpenStreetMap as the reference.

OpenStreetMap supplies the border with India and Myanmar and the outline of every upazila it has.  Where it lumps
several of today's upazilas or city thanas together, LGED's (or geoBoundaries') line divides them inside its outline.
Unions are cut or stretched to the new outline, so every border is one line shared by both sides.

    python borders.py judge BEFORE.pkl PARTITION.pkl OSM_ADMIN.pkl UN_ADM3.shp osm_off.json

lists the exceptions: patches of land that OpenStreetMap gives to one upazila and LGED to another, where the UN / BBS
borders agree with LGED and following OpenStreetMap would be a plain mistake: the patch is mostly over 1 km across, or it
is mostly over 600 m across and holds a quarter or more of a union.  There LGED's line stays.
osm_off.json holds one point in each.  See docs/METHOD.md, section 8.

OpenStreetMap's areas run 22 km out to sea.  Here they end at the coast, but take in the channels between the islands (up to
15 km wide), so that a border runs through a channel once instead of around every sandbar.
"""
import sys, json, time, pickle, warnings
import multiprocessing as mp
warnings.filterwarnings('ignore')
import numpy as np, shapely, geopandas as gpd, pandas as pd

M = 32646
SEAM, NEAR_BORDER, SEA_KM2, CHANNEL = 40, 6000, 60, 7500                 # metres, metres, square km, half a channel's width in metres
union = lambda g: shapely.union_all(np.asarray(g))
km2 = lambda g: shapely.area(g) / 1e6


def solid(g):
    """polygons only, valid"""
    g = shapely.make_valid(g)
    if g.geom_type in ('Polygon', 'MultiPolygon'):
        return g
    return union([p for p in shapely.get_parts(g) if p.geom_type in ('Polygon', 'MultiPolygon')] or [shapely.Polygon()])


def join(g):
    return solid(shapely.union_all(g, grid_size=.01))


solids = lambda g: np.array([solid(x) for x in g])


def tiles(g, size=6000):
    """cut one big shape into small ones by halving"""
    out, todo = [], [g]
    while todo:
        g = todo.pop()
        if g.is_empty:
            continue
        a, b, c, d = g.bounds
        if max(c - a, d - b) <= size:
            out += [p for p in shapely.get_parts(g) if p.geom_type == 'Polygon' and p.area > 1]; continue
        if c - a > d - b:
            m = (a + c) / 2; two = (a, b, m, d), (m, b, c, d)
        else:
            m = (b + d) / 2; two = (a, b, c, m), (a, m, c, d)
        todo += [solid(shapely.clip_by_rect(g, *q)) for q in two]
    return out


def share_one(job):
    """a tile of land and the cells around it (cut to its surroundings) -> [(cell, its part of the gaps)]"""
    p, who, near, step = job
    left = solid(shapely.difference(p, union(near)))
    out = []
    if left.area < 1:
        return out
    # 1. narrow seams: whoever comes first takes the strip along its edge
    grown = list(near)
    for k, g in enumerate(near):
        take = solid(shapely.intersection(shapely.buffer(g, SEAM, quad_segs=2), left))
        if take.area > 0:
            out.append((who[k], take)); grown[k] = union([g, take]); left = solid(shapely.difference(left, take))
    # 2. wider gaps: split along the line half way between the neighbours
    left = [q for q in shapely.get_parts(left) if q.area > 1]
    if left:
        xy = [shapely.get_coordinates(shapely.segmentize(shapely.boundary(g), step)) for g in grown]
        own = np.concatenate([np.full(len(q), k) for k, q in enumerate(xy)]); xy = np.concatenate(xy)
        q = union(left); x0, y0, x1, y1 = q.bounds
        w = max(300, min((k for k in (SEAM, 400, 1500, 6000, 30000) if all(shapely.dwithin(grown, q, k))), default=30000)) + max(x1 - x0, y1 - y0) / 2
        hit = (xy[:, 0] > x0 - w) & (xy[:, 0] < x1 + w) & (xy[:, 1] > y0 - w) & (xy[:, 1] < y1 + w)
        if hit.any():
            xy, own = xy[hit], own[hit]
        xy, i = np.unique(np.round(xy, 1), axis=0, return_index=True); own = own[i]
        if len(set(own)) == 1:
            return out + [(who[own[0]], q)]
        v = shapely.get_parts(shapely.voronoi_polygons(shapely.multipoints(xy), extend_to=shapely.box(*q.bounds).buffer(5000)))
        v = v[shapely.intersects(v, q)]
        i, j = shapely.STRtree(v).query(shapely.points(xy), predicate='intersects')
        for k in np.unique(own[i]):
            take = solid(shapely.intersection(union(v[np.unique(j[own[i] == k])]), q))
            if take.area > 0:
                out.append((who[k], take))
    return out


def share(cells, space, pool, step=60):
    """Give every part of `space` that no cell holds to the nearest cell.  Returns the cells, grown, and what each one got."""
    cells = np.array(cells, dtype=object)
    tree, size, jobs = shapely.STRtree(cells), shapely.area(cells), []
    for p in tiles(solid(space)):
        reach, who = SEAM, tree.query(p, predicate='dwithin', distance=SEAM)
        if shapely.area(shapely.clip_by_rect(cells[who], *p.bounds)).sum() < .8 * p.area:         # open space: every cell that can be nearest somewhere in it
            a, b, c, d = p.bounds
            reach = shapely.distance(p, cells[tree.nearest(p)]) + np.hypot(c - a, d - b)
            who = tree.query(p, predicate='dwithin', distance=reach)
        who = sorted(who, key=lambda k: size[k]); a, b, c, d = p.bounds; r = reach + 1500
        near = [solid(shapely.clip_by_rect(cells[k], a - r, b - r, c + r, d + r)) for k in who]
        jobs.append((p, who, near, step))
    got = {}
    for rows in pool.map(share_one, jobs, chunksize=16):
        for k, g in rows:
            got.setdefault(k, []).append(g)
    for (k, _), g in zip(got.items(), pool.map(join, [[cells[k], *g] for k, g in got.items()], chunksize=4)):
        cells[k] = g
    return cells, got


def tidy(cells, least=.6):
    """small cut-off corners go to the neighbour they share the longest edge with; islands stay"""
    cells = list(cells); tree = shapely.STRtree(cells); add = {}
    for i, g in enumerate(cells):
        parts = shapely.get_parts(g)
        if len(parts) < 2:
            continue
        big = max(p.area for p in parts); keep = []
        for p in parts:
            if p.area < big and km2(p) < least:
                k = [(shapely.intersection(shapely.boundary(p), cells[j].buffer(1)).length, j) for j in tree.query(p, predicate='dwithin', distance=1) if j != i]
                if k and max(k)[0] > .3 * p.length:
                    add.setdefault(max(k)[1], []).append(p); continue
            keep.append(p)
        cells[i] = shapely.multipolygons(keep) if len(keep) > 1 else keep[0]
    for i, p in add.items():
        cells[i] = solid(union([shapely.buffer(cells[i], .01), *p]))
    return cells


def cross(job):
    """the patches two areas share, split where they are narrower than 150 m (there the lines as good as meet)"""
    out = []
    for p in shapely.get_parts(solid(shapely.intersection(*job))):
        if p.geom_type == 'Polygon' and p.area > 2e5 and not p.buffer(-150, quad_segs=1).is_empty:
            out += [solid(q) for q in shapely.get_parts(solid(p.buffer(-75, quad_segs=2).buffer(76, quad_segs=2).intersection(p))) if q.area > 2e5]
    return [q for p in out for q in shapely.get_parts(p) if q.geom_type == 'Polygon']


def wide(p, over):
    """how much of the patch is at least that wide"""
    p = p.simplify(10)
    return p.buffer(-over / 2, quad_segs=1).buffer(over / 2, quad_segs=2).intersection(p).area / p.area


def overlaps(a, b):
    """square km that each of a shares with each of b"""
    i, j = shapely.STRtree(b).query(a, predicate='intersects')
    out = np.zeros((len(a), len(b)))
    out[i, j] = km2(shapely.intersection(a[i], b[j]))
    return out


def one_union(job):
    """unions of one upazila, cut to its new outline and stretched to fill it"""
    cell, parts, name = job
    parts = solids(shapely.intersection(solids(parts), cell, grid_size=.01))
    got = {}
    for q in tiles(cell):
        a, b, c, d = q.bounds
        gap = solid(q.difference(union(parts))) if len(parts) else q
        if gap.area < 1:
            continue
        for reach in (SEAM, 1500, 6000, 1e6):
            who = np.nonzero(shapely.dwithin(parts, gap, reach))[0]
            if len(who):
                break
        r = reach + 1500
        near = [solid(shapely.clip_by_rect(parts[k], a - r, b - r, c + r, d + r)) for k in who]
        for k, g in share_one((gap, who, near, 60)):
            got.setdefault(k, []).append(g)
    for k, g in got.items():
        parts[k] = join([parts[k], *g])
    return tidy(parts, .2)


def fit_unions(un, admin, pool):
    """un: table of unions (upazila, name, kind, geometry).  A union that now lies mostly in the next upazila moves there."""
    u, cells = un.to_crs(M), admin.to_crs(M).set_index('id').geometry
    U, C = solids(u.geometry), solids(cells)
    o = overlaps(U, C)
    at = pd.Index(cells.index).get_indexer(u.upazila); own = o[np.arange(len(u)), at]
    best = o.argmax(1); has = np.isin(np.arange(len(C)), at)
    go = (best != at) & (own < .4 * km2(U)) & has[best] & (o.max(1) > 0)
    print('unions that change upazila: %d' % go.sum(), [(u['name'].iloc[k], u.upazila.iloc[k], cells.index[best[k]]) for k in np.nonzero(go)[0]])
    u['upazila'] = np.where(go, cells.index.values[best], u.upazila)
    rows = u.groupby('upazila', sort=False).indices
    jobs = [(cells[k], U[i], k) for k, i in rows.items()]
    new = np.array([None] * len(u), dtype=object)
    for (k, i), g in zip(rows.items(), pool.map(one_union, jobs, chunksize=4)):
        new[i] = g
    u['geometry'] = new
    gone = u.geometry.is_empty | (u.area < 2e4)
    print('unions left with no land: %d' % gone.sum(), u['name'][gone].tolist())
    return u[~gone].to_crs(4326)


def fit(admin, lost, nodata, osm, off, pool):
    """admin, lost: our upazilas (with and without an LGED sheet); osm: table of OpenStreetMap's areas (id, level, geometry);
    off: points in the patches where LGED's line stays; None returns the patches instead.
    Returns admin, lost, the land border as a line, the pieces of land no LGED sheet covers, and the sea with its channels."""
    say = lambda *x: print(*x, round(time.time() - t), 's', flush=True); t = time.time()
    a, l = admin.to_crs(M), lost.to_crs(M)
    A, L, hole = solids(a.geometry), solids(l.geometry), solids(nodata.to_crs(M))
    osm = osm.to_crs(M)
    state = solid(osm.geometry[osm.level == '2'].iloc[0])
    unit = list(solids(osm.geometry[osm.level == '6']))

    # ---------- land: OpenStreetMap's country without the open sea
    rough = union([g.simplify(50) for g in [*A, *L, *hole]])               # exact unions of whole countries are slow
    beyond = solid(state.simplify(20).difference(rough.buffer(300, quad_segs=2)))
    core = [p for p in shapely.get_parts(beyond.buffer(-1500, quad_segs=2)) if km2(p) > SEA_KM2]
    sea = union(core).buffer(1700)
    border = shapely.boundary(state).difference(sea.buffer(2500))       # the part shared with India and Myanmar
    border = union([p for p in shapely.get_parts(shapely.line_merge(border)) if p.length > 5000])
    strip = border.simplify(100).buffer(NEAR_BORDER).difference(sea)
    land = solid(union([union(shapely.buffer([*A, *L, *hole], SEAM, quad_segs=2)).buffer(-SEAM, quad_segs=2), strip]).intersection(state))
    land = union([shapely.Polygon(p.exterior, [h for h in p.interiors if km2(shapely.Polygon(h)) > 1]) for p in shapely.get_parts(land)])     # no pinholes
    ground = land
    wide = union(shapely.buffer(shapely.simplify(shapely.get_parts(land), 60), CHANNEL, quad_segs=3)).buffer(-CHANNEL, quad_segs=3)
    channels = solid(shapely.intersection(wide, state).difference(land))
    channels = union([p for p in shapely.get_parts(channels) if p.buffer(-60, quad_segs=1).area > 0])
    land = union([land, channels.buffer(.02)])
    land = union([shapely.Polygon(p.exterior, [h for h in p.interiors if km2(shapely.Polygon(h)) > 40]) for p in shapely.get_parts(land)])

    # ---------- OpenStreetMap's units, and what its districts hold but its upazilas do not
    bare = [solid(solid(d.difference(union([u for u in unit if u.intersects(d)]))).intersection(ground)) for d in solids(osm.geometry[osm.level == '5'])]
    unit += [p for g in bare for p in shapely.get_parts(g.buffer(-30).buffer(30).intersection(g)) if p.geom_type == 'Polygon' and km2(p) > .5]
    unit = np.array(unit, dtype=object)
    parts = [solid(shapely.clip_by_rect(land, *u.bounds)) for u in unit]
    unit = solids([u.intersection(p) for u, p in zip(unit, parts)])
    unit = unit[km2(unit) > .3]
    say('  land, %d units' % len(unit))

    # ---------- whose land is it: the upazila it matches, and any that OpenStreetMap does not know yet
    old = np.array([*A, *L], dtype=object); size = km2(old)
    o = overlaps(old, unit)
    best, main = o.argmax(1), o.argmax(0)
    known = main[best] == np.arange(len(old))                              # the biggest one in its unit
    city = np.array([False] * len(A) + list(l.nomap == 'thana'))
    member = np.zeros(o.shape, bool); member[np.arange(len(old)), best] = True
    member |= (o > .14 * size[:, None]) & ~known[:, None] & ~city[:, None]
    for k in np.nonzero(~member.any(0))[0]:
        member[main[k], k] = True
    held = [[] for _ in old]
    for k, u in enumerate(unit):
        who = np.nonzero(member[:, k])[0]
        if len(who) == 1:
            held[who[0]].append(u); continue
        who = sorted(who, key=lambda i: size[i]); piece, taken = [], shapely.Polygon()
        for i in who:                                                    # LGED's sheets overlap by metres
            g = solid(old[i].intersection(u).difference(taken)); piece.append(g); taken = taken.union(g)
        ok = [i for i, g in enumerate(piece) if g.area > 0]
        for i, g in zip(ok, share([piece[i] for i in ok], u, pool)[0]):
            held[who[i]].append(g)
    cells = np.array([join(g) if g else shapely.Polygon() for g in held], dtype=object)
    say('  units given out')
    cells, _ = share(cells, land, pool)
    say('  gaps shared')

    # ---------- where LGED's line stays
    before, _ = share(old, ground, pool)
    i, j = shapely.STRtree(cells).query(before[:len(A)], predicate='intersects')            # only LGED's own land is in question
    pairs = [(x, y) for x, y in zip(i, j) if x != y]
    patches = [(x, y, p) for (x, y), g in zip(pairs, pool.map(cross, [(before[x], cells[y]) for x, y in pairs], chunksize=20)) for p in g]
    say('  %d patches where the two differ' % len(patches))
    if off is None:
        return patches, before
    at, k = shapely.STRtree([p for *_, p in patches]).query(gpd.GeoSeries(gpd.points_from_xy(*np.transpose(off)), crs=4326).to_crs(M).values, predicate='within')
    k = np.unique(k); give, take = {}, {}
    for x, y, p in (patches[q] for q in k):
        for g in give.get(y, []):                                       # LGED's sheets overlap by metres
            if g.intersects(p):
                p = solid(p.difference(g))
        give.setdefault(y, []).append(p); take.setdefault(x, []).append(p)
    for y, g in give.items():
        cells[y] = solid(shapely.difference(cells[y], union(g), grid_size=.01))
    for x, g in take.items():
        cells[x] = join([cells[x], *g])
    print('LGED kept in %d patches, %.0f square km' % (len(k), sum(km2(patches[q][2]) for q in k)))
    cells, _ = share(tidy(cells), land, pool)                              # and the slits that leaves
    cells = solids(shapely.set_precision(cells, .01))
    a['geometry'], l['geometry'] = cells[:len(A)], cells[len(A):]

    # ---------- land that no LGED sheet draws
    tree, bare = shapely.STRtree(A), []
    for q in tiles(ground, 12000):
        i = tree.query(q, predicate='intersects')
        g = q.difference(union(shapely.clip_by_rect(A[i], *q.bounds))) if len(i) else q
        bare += [p for p in shapely.get_parts(solid(g)) if km2(p) > .05 and not p.buffer(-60, quad_segs=1).is_empty]     # not the strips along the border
    change = pd.Series([km2(x.symmetric_difference(y)) / km2(x) * 100 for x, y in zip(old, cells)], index=[*a.id, *l.id])
    print('upazilas whose area changed by more than 10 %%: %d, by more than 30 %%: %s' % ((change > 10).sum(), change[change > 30].round().astype(int).to_dict()))
    say('  done')
    return a.to_crs(4326), l.to_crs(4326), border, bare, solid(state.difference(ground))


def judge(areas, partition, osm, un, out):
    e, nodata, osm = pickle.load(open(areas, 'rb')), pickle.load(open(partition, 'rb'))[1], pd.read_pickle(osm)
    with mp.Pool() as pool:
        patches, before = fit(e['admin'], e['lost'], gpd.GeoSeries(nodata, crs=M), osm, None, pool)
        G = np.array([p for *_, p in patches], dtype=object)
        big, vast = (np.array(pool.starmap(wide, [(g, w) for g in G], chunksize=50)) > .35 for w in (600, 1000))
    u = e['unions'].to_crs(M)
    U, name = solids(u.geometry), pd.Index([*e['admin'].id, *e['lost'].id])
    i, j = shapely.STRtree(U).query(G, predicate='intersects')
    mine = name.get_indexer(u.upazila)[j] == np.array([p[0] for p in patches])[i]
    much = shapely.area(shapely.intersection(G[i], U[j])) > .25 * shapely.area(U[j])
    heart = np.isin(np.arange(len(G)), i[mine & much])
    H = solids(gpd.read_file(un).to_crs(M).geometry)
    twin, o = overlaps(before, H).argmax(0), overlaps(G, H)
    side = lambda who: np.array([o[r, twin == k].sum() for r, k in enumerate(who)])
    lged, other = side([p[0] for p in patches]), side([p[1] for p in patches])
    keep = (vast | (big & heart)) & (lged > other)
    at = gpd.GeoSeries(shapely.point_on_surface(G[keep]), crs=M).to_crs(4326)
    json.dump([[round(p.x, 5), round(p.y, 5)] for p in at], open(out, 'w'), separators=(',', ':'))
    a = km2(G)
    print('patches: %d, %.0f square km; over 1 km across %d; LGED kept in %d, %.0f square km' % (len(G), a.sum(), vast.sum(), keep.sum(), a[keep].sum()))


if __name__ == '__main__':
    globals()[sys.argv[1]](*sys.argv[2:])

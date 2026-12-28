"""What OpenStreetMap adds to the LGED sheets.  One map, one switch per feature, no feature drawn twice.

Used by build_tiles.py.  Of two sources for the same thing the weaker one is left out (measured nationwide, see docs/METHOD.md):
  LGED wins   roads, rivers, forest, settlement, schools, clinics, markets, mosques, police, post offices
  OSM wins    railways
  OSM only    town streets, lanes, ponds, metro, hospitals, universities, stations, ferry ghats, temples, parks, river and road names ...
On land no LGED sheet covers ("bare": 62 upazilas and thanas, the southern Sundarbans) OSM fills every feature under the same name.
Input is a Geofabrik "free shapefile" extract.  (c) OpenStreetMap contributors, ODbL.  Every OSM feature carries o=1.
"""
import os, re, warnings
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd, geopandas as gpd, shapely, cv2
from scipy.ndimage import uniform_filter
from scipy.spatial import cKDTree
warnings.filterwarnings('ignore')

M = 32646
BANGLA, LATIN = re.compile('[\u0980-\u09ff]'), re.compile('[A-Za-z]')
MAIN = {'motorway': 'rd_national', 'trunk': 'rd_national', 'primary': 'rd_regional', 'secondary': 'rd_zila', 'tertiary': 'rd_upz_p'}
MAIN.update({k + '_link': v for k, v in MAIN.items()})
ROAD = {**MAIN, **dict.fromkeys(('unclassified', 'residential', 'living_street', 'unknown', 'pedestrian'), 'rd_street'),
        **dict.fromkeys(('service', 'track', 'path', 'footway', 'steps', 'cycleway', 'bridleway', *('track_grade%d' % i for i in range(1, 6))), 'rd_path')}
LAND = {**dict.fromkeys(('park', 'grass', 'recreation_ground', 'cemetery', 'meadow', 'heath', 'allotments'), 'park'),
        **dict.fromkeys(('industrial', 'commercial', 'retail', 'military', 'quarry'), 'works')}
BARE_LAND = {'forest': 'forest', 'nature_reserve': 'forest', 'scrub': 'forest', 'orchard': 'forest', 'residential': 'settlement'}
# only OSM has these ...
POI = {'airport': 'airport', 'airfield': 'airport', 'railway_station': 'station', 'railway_halt': 'station', 'ferry_terminal': 'ferry', 'bus_station': 'bus',
       'hospital': 'hospital', 'university': 'university', 'fire_station': 'fire', 'bank': 'bank', 'hindu': 'temple', 'buddhist': 'pagoda',
       'christian': 'church', 'christian_catholic': 'church', 'christian_anglican': 'church',
       'monument': 'sight', 'memorial': 'sight', 'museum': 'sight', 'attraction': 'sight', 'archaeological': 'sight', 'ruins': 'sight'}
# ... and these fill in where there is no LGED sheet
BARE_POI = {'school': 'school', 'kindergarten': 'school', 'college': 'college', 'police': 'police', 'post_office': 'post', 'market_place': 'market', 'clinic': 'hospital',
            'muslim': 'mosque', 'muslim_sunni': 'mosque', 'muslim_shia': 'mosque'}
GRID = 100                                   # metres, for street densities


def names(s):
    """split a name into what the page draws as text (Latin: n) and what it draws as a picture (Bangla: b)"""
    n, b = [], []
    for t in s.fillna(''):
        t = re.sub(r'\s+', ' ', str(t)).strip()
        if not BANGLA.search(t):
            n.append(t if LATIN.search(t) else ''); b.append('')
        elif not LATIN.search(t):
            n.append(''); b.append(t)
        else:                                          # both scripts in one name: keep the Bangla part
            keep = ' '.join(w for w in re.split(r'[\s|,/()\[\]-]+', t) if w and not LATIN.search(w))
            n.append(''); b.append(keep if len(keep) > 2 else t)
    return n, b


def read(job):
    src, name = job
    d = gpd.read_file(os.path.join(src, 'gis_osm_%s_free_1.shp' % name), engine='pyogrio').to_crs(M)
    return name, d[[c for c in ('fclass', 'name', 'population', 'geometry') if c in d]]


def samples(lines, step):
    L = shapely.length(lines)
    n = np.maximum(1, (L / step).astype(int))
    i = np.repeat(np.arange(len(lines)), n)
    k = np.concatenate([np.arange(m) for m in n]) if len(n) else np.zeros(0)
    return shapely.get_coordinates(shapely.line_interpolate_point(lines[i], (k + .5) / n[i], normalized=True)), i, L[i] / n[i] if len(n) else np.zeros(0)


def clip(d, zones, want):
    """the part of d inside zones; whole features are passed through untouched"""
    tree = shapely.STRtree(zones)
    g = d.geometry.values
    fi, zi = tree.query(g, predicate='intersects')
    inside = shapely.covers(zones[zi], g[fi])
    whole = np.unique(fi[inside])
    cut = ~np.isin(fi, whole)
    pieces, at = shapely.get_parts(shapely.intersection(shapely.make_valid(g[fi[cut]]), zones[zi[cut]]), return_index=True)
    ok = np.isin(shapely.get_type_id(pieces), want)
    out = pd.concat([d.iloc[whole], d.iloc[fi[cut][at[ok]]].set_geometry(pieces[ok], crs=d.crs)])
    return out


def share_near(lines, tree, reach, step=25):
    """for each line, the share of its length that has a tree point within reach"""
    p, i, w = samples(lines, step)
    near = np.isfinite(tree.query(p, distance_upper_bound=reach, workers=-1)[0])
    return np.bincount(i, w * near, len(lines)) / np.maximum(np.bincount(i, w, len(lines)), 1e-9)


def towns(street, lged, country):
    """Where OSM has a dense web of streets that LGED's sheet does not show: towns.  A mask on a 100 m grid."""
    x0, y0, x1, y1 = country
    size = (int((y1 - y0) / GRID) + 1, int((x1 - x0) / GRID) + 1)
    def dens(p, w):
        c = ((p - (x0, y0)) / GRID).astype(int)
        ok = (c[:, 0] >= 0) & (c[:, 1] >= 0) & (c[:, 0] < size[1]) & (c[:, 1] < size[0])
        g = np.zeros(size); np.add.at(g, (c[ok, 1], c[ok, 0]), w[ok])
        return uniform_filter(g, 9) / GRID ** 2 * 1000                       # km per square km, over about 900 m
    a, b = dens(*street), dens(*lged)
    m = ((a > 9) & (a > 1.5 * b)).astype(np.uint8)
    disc = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
    m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_CLOSE, disc(4)), cv2.MORPH_OPEN, disc(3))
    n, lab, stat, _ = cv2.connectedComponentsWithStats(m)
    m = np.isin(lab, [i for i in range(1, n) if stat[i, cv2.CC_STAT_AREA] > 60])   # over 0.6 square km
    print('towns with their own streets: %d, %.0f square km' % ((stat[1:, cv2.CC_STAT_AREA] > 60).sum(), m.sum() * GRID ** 2 / 1e6))
    def inside(p):
        c = np.clip(((p - (x0, y0)) / GRID).astype(int), 0, (size[1] - 1, size[0] - 1))
        return m[c[:, 1], c[:, 0]]
    return inside


def reach(blanks, lged, country):
    """the empty parts of a sheet, stretched until they meet what the sheet does draw"""
    g = lged.geometry.values[~lged.layer.isin(['point', 'label']).values]
    tree, out = shapely.STRtree(g), []
    for b in blanks:
        wide = b.buffer(4000)
        near = g[tree.query(wide, predicate='intersects')]
        solid = shapely.get_type_id(near) == 3
        drawn = shapely.union_all(np.concatenate([shapely.make_valid(near[solid]), shapely.buffer(near[~solid], 100)])) if len(near) else shapely.Polygon()
        out.append(shapely.make_valid(wide.intersection(country).difference(drawn)))
    return out


def fill(src, lged, lost, blanks, holes, country):
    """lged: features of the sheets (layer, c, t, geometry), lost: upazilas without a sheet (for their names), blanks: empty parts of sheets,
    holes: all land no sheet draws, country: all of it.  All in metres (EPSG 32646).  Returns a table of features to add: layer, c, geometry, n, b, r."""
    with ProcessPoolExecutor(4) as pool:
        O = dict(pool.map(read, [(src, n) for n in ('roads', 'water_a', 'landuse_a', 'waterways', 'railways', 'places', 'pois', 'pois_a', 'transport', 'transport_a', 'pofw', 'pofw_a')]))
    out = []
    shapely.prepare(country)
    for k in O:                                        # the extract reaches into India and Myanmar
        O[k] = O[k][shapely.intersects(country, O[k].geometry.values)]
    bare = reach(blanks, lged, country) + list(holes)
    zones = shapely.get_parts(shapely.make_valid(np.asarray(bare)))
    zones = zones[shapely.get_type_id(zones) == 3]
    zt = shapely.STRtree(zones)
    in_bare = lambda g: np.isin(np.arange(len(g)), zt.query(g, predicate='intersects')[0])
    by = lambda *c: lged[lged.c.isin(c)]

    def put(layer, d, c=None, named=False):
        d = d[['geometry'] + [k for k in ('c', 'name', 'r') if k in d]].copy()
        if c is not None:
            d['c'] = c
        d['layer'] = layer
        d['n'], d['b'] = names(d.name) if named else ('', '')
        out.append(d.drop(columns='name', errors='ignore'))
        print('  %-10s %s' % (layer, d.c.value_counts().to_dict()), flush=True)

    # ---------- roads
    r = O['roads'][O['roads'].fclass.isin(ROAD)].copy(); r['c'] = r.fclass.map(ROAD)
    there = clip(r, zones, (1,))
    put('line', there)
    rest = r[~in_bare(r.geometry.values)]
    lg = lged[lged.c.str.startswith('rd_')]
    lp, li, lw = samples(lg.geometry.values, 25)
    small = rest[rest.c.isin(['rd_street', 'rd_path'])]
    sp, si, sw = samples(small.geometry.values, 25)
    street = small.c.values[si] == 'rd_street'
    inside = towns((sp[street], sw[street]), (lp, lw), lged.total_bounds)
    part = np.bincount(si, inside(sp), len(small)) / np.bincount(si, minlength=len(small))
    town = small[part > .5]
    town = town[share_near(town.geometry.values, cKDTree(lp), 45) < .5]        # the ones LGED draws already are left out
    put('line', town)
    major = rest[rest.c.isin(['rd_national', 'rd_regional']) & ~rest.fclass.str.endswith('_link')]
    alone = major[share_near(major.geometry.values, cKDTree(lp), 400) < .2]     # highways built since the sheets were drawn
    joined = shapely.get_parts(shapely.line_merge(shapely.union_all(alone.geometry.values)))
    groups = gpd.GeoSeries(joined, crs=M).buffer(400).union_all()
    big = [z for z in shapely.get_parts(groups) if shapely.length(shapely.intersection(joined, z)).sum() > 4000]
    if big:
        keep = clip(alone, np.array(big), (1,)); put('line', keep)
        print('   highways LGED lacks: %.0f km' % (keep.length.sum() / 1000), keep.name.dropna().value_counts().head(8).to_dict())

    # ---------- road names: OSM's own streets keep theirs, LGED's highways borrow theirs
    named = pd.concat([there, town]); named = named[named.name.notna() & (named.c != 'rd_path')]
    put('roadname', named.assign(c=np.where(named.c == 'rd_street', 'street', 'main')), named=True)
    big = r[r.name.notna() & r.c.isin(['rd_national', 'rd_regional', 'rd_zila'])]
    bp, bi, _ = samples(big.geometry.values, 25)
    hw = by('rd_national', 'rd_regional', 'rd_zila'); hp, hi, _ = samples(hw.geometry.values, 100)
    d, j = cKDTree(bp).query(hp, distance_upper_bound=90, workers=-1)
    t = pd.DataFrame(dict(i=hi, name=np.where(np.isfinite(d), big.name.values[bi[np.minimum(j, len(bi) - 1)]], '')))
    top = t.groupby('i').name.agg(lambda s: s.value_counts().index[0] if s.value_counts().iloc[0] > .5 * len(s) else '')
    put('roadname', gpd.GeoDataFrame(dict(name=top.values), geometry=hw.geometry.values[top.index], crs=M).query("name != ''"), 'main', named=True)

    # ---------- railways: OSM everywhere
    rail = clip(O['railways'], np.array([country.buffer(300)]), (1,))
    dhaka = shapely.distance(rail.geometry.values, shapely.Point(235000, 2632000)) < 60000       # two stray lines elsewhere are tagged as metro
    put('line', rail[rail.fclass != 'tram'].assign(c=lambda d: np.where((d.fclass == 'subway') & dhaka[rail.fclass != 'tram'], 'metro', 'railway')))

    # ---------- water
    w = O['water_a'].copy(); w['a'] = w.area; g = w.geometry.values
    riverish = w.name.fillna('').str.contains(r'[Rr]iver|নদী|নদ\b|[Nn]adi|riviere|[Kk]hal\b|খাল') | (w.fclass == 'riverbank') | ((w.a > 3e5) & (4 * np.pi * w.a / w.length ** 2 < .08))
    b = in_bare(g)
    wet = w.fclass == 'wetland'
    mangrove = wet & (shapely.get_y(shapely.centroid(g)) < 2.52e6)                # the Sundarbans are tagged as wetland
    k = np.where(mangrove, 'forest', np.where(riverish, 'river_wide', np.where(w.a > 5e4, 'waterbody', 'pond')))
    put('area', clip(w.assign(c=k)[b & (~wet | mangrove)], zones, (3,)))
    known = shapely.STRtree(by('river_wide', 'waterbody').geometry.values)
    o = w[~b & ~wet & (w.a < 5e4) & ~riverish]
    o = o[~np.isin(np.arange(len(o)), known.query(o.geometry.values, predicate='intersects')[0])]
    put('area', o, 'pond')
    ww = O['waterways'].copy(); ww['name'] = ww.name.str.replace('riviere', '').str.strip()
    line = clip(ww, zones, (1,))
    wb = shapely.STRtree(g[~wet & (w.a > 5e4)]); lines = line.geometry.values
    mid = shapely.line_interpolate_point(lines, .5, normalized=True)
    put('line', line[~np.isin(np.arange(len(line)), wb.query(mid, predicate='intersects')[0])], 'river_small')
    put('rivername', ww[(ww.fclass == 'river') & ww.name.fillna('').ne('')], 'river', named=True)

    # ---------- land
    l = O['landuse_a']
    put('area', l[l.fclass.isin(LAND)].assign(c=lambda d: d.fclass.map(LAND)))
    swamp = shapely.union_all(shapely.make_valid(g[mangrove]), grid_size=.01); shapely.prepare(swamp)
    reserve = ((l.fclass == 'nature_reserve') & (shapely.area(shapely.intersection(shapely.make_valid(l.geometry.values), swamp)) > .3 * l.area)).values
    put('area', clip(l[l.fclass.isin(BARE_LAND) & ~reserve].assign(c=lambda d: d.fclass.map(BARE_LAND)), zones, (3,)))
    # The Sundarbans: OSM's mangrove leaves its tidal rivers open, and has no other shape for them.  What the reserve holds besides mangrove is river.
    rivers = shapely.union_all(shapely.make_valid(l.geometry.values[reserve]), grid_size=.01).difference(swamp)
    rivers = gpd.GeoDataFrame(geometry=[q for q in shapely.get_parts(rivers) if q.geom_type == 'Polygon' and q.area > 2000], crs=l.crs)
    if len(rivers):
        put('area', clip(rivers, zones, (3,)), 'river_wide')

    # ---------- places and services
    p = pd.concat([O[n] for n in ('pois', 'pois_a', 'transport', 'transport_a', 'pofw', 'pofw_a')]).sort_values('name')       # named ones first
    p = p[p.fclass.isin({**POI, **BARE_POI})].copy()
    p['geometry'] = shapely.point_on_surface(p.geometry.values)
    b = in_bare(p.geometry.values)
    p['c'] = np.where(b, p.fclass.map({**POI, **BARE_POI}), p.fclass.map(POI)); p = p[p.c.notna()]
    cell = pd.DataFrame(dict(c=p.c, x=(p.geometry.x / 150).round(), y=(p.geometry.y / 150).round()))
    p = p[~cell.duplicated().values]                                                # often mapped both as a point and as an outline
    xy = shapely.get_coordinates(p.geometry.values)
    def close(c, reach):
        return np.isfinite(cKDTree(shapely.get_coordinates(by(*c).geometry.values)).query(xy, distance_upper_bound=reach)[0])
    title = p.name.fillna('').str.lower()
    twice = (p.c == 'hospital') & (close(['uhc', 'fwc', 'clinic'], 200) | (~in_bare(p.geometry.values) & title.str.contains('upazila health|upazilla health|community clinic|উপজেলা স্বাস্থ্য|কমিউনিটি ক্লিনিক')))
    twice |= (p.c == 'university') & (close(['college'], 200) | title.str.contains(r'college(?!.*univ)|কলেজ'))
    put('point', p[~twice], named=True)

    # ---------- names of places
    n = O['places']; n = n[n.name.notna() & n.fclass.isin(['village', 'suburb', 'hamlet', 'locality', 'island', 'town', 'city', 'national_capital'])].copy()
    n['r'] = -pd.to_numeric(n.population, errors='coerce').fillna(0).astype(int)
    town = n[n.fclass.isin(['town', 'city', 'national_capital'])]
    have = cKDTree(shapely.get_coordinates(by('lbl_place', 'lbl_union').geometry.values))
    n = n[~n.fclass.isin(['town', 'city', 'national_capital'])]
    n = n[~np.isfinite(have.query(shapely.get_coordinates(n.geometry.values), distance_upper_bound=700)[0])]
    put('label', n, 'lbl_place', named=True)
    # headquarters of the upazilas LGED has no map for: the town inside, else the middle
    rows = []
    for u in lost.itertuples():
        t = town[shapely.intersects(town.geometry.values, u.geometry)] if u.nomap == 'upazila' else town[:0]
        at = t.sort_values('r').geometry.iloc[0] if len(t) else u.geometry.representative_point()
        rows.append(dict(c='lbl_upazila', layer='label', n=u.name, b='', geometry=at, seat=len(t) > 0))
    rows = gpd.GeoDataFrame(rows, crs=M)
    out.append(rows.drop(columns='seat'))
    out.append(rows[rows.seat].assign(layer='point', c='hq_upazila', n=''))
    print('  unmapped upazilas named: %d, with a known town: %d' % (len(rows), rows.seat.sum()), flush=True)
    d = gpd.GeoDataFrame(pd.concat(out, ignore_index=True), crs=M)
    d['r'] = d.r.fillna(0).astype(int)
    return d

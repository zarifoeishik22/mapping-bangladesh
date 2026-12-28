"""Areas people can pick and cut to: upazilas, their unions and municipalities, districts, divisions.

    python build_areas.py UPAZILA_DATA PARTITION.pkl UNIONS.gpkg ADM3.geojson ADM2.geojson OSM_ADMIN.pkl WORK SITE

OSM_ADMIN.pkl (fetch_osm_borders.py) is the reference for every border, see borders.py.  ADM3 / ADM2 are geoBoundaries
(CC BY 4.0): they name the upazilas LGED publishes no map for and divide the city thanas OpenStreetMap lumps together.  Writes SITE/areas/<upazila id>.json, SITE/areas/district|division/<name>.json,
SITE/areas/index.json (search list of unions) and WORK/areas.pkl, which build_tiles.py uses.
"""
import sys, os, re, json, gzip, pickle, shutil, warnings
import multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
warnings.filterwarnings('ignore')
import shapely, pandas as pd, geopandas as gpd
import build_tiles as T, borders

slug = lambda t: re.sub(r'[^a-z0-9]+', '-', str(t).lower()).strip('-')
polys = lambda g: shapely.MultiPolygon([p for p in shapely.get_parts(shapely.make_valid(g)) if p.geom_type == 'Polygon'])


def missing(admin, nodata, adm3, adm2):
    """upazilas and city thanas without an LGED map: the reference outline, inside the area no sheet covers"""
    hole = shapely.union_all([shapely.make_valid(g) for g in nodata.to_crs(32646)])
    ref, dis = gpd.read_file(adm3).to_crs(32646), gpd.read_file(adm2).to_crs(32646)
    own = admin.to_crs(32646)
    own['at'] = own.geometry.representative_point()
    rows = []
    for r in ref.itertuples():
        g = polys(shapely.make_valid(r.geometry).intersection(hole))
        if g.area < .66 * r.geometry.area:
            continue
        home = dis[dis.contains(r.geometry.representative_point())]
        home = home.iloc[0] if len(home) else dis.iloc[dis.distance(r.geometry.representative_point()).values.argmin()]
        title, home = home.shapeName, home.geometry
        kin = own[own['at'].within(home)]
        if len(kin):
            district, division = kin.district.mode()[0], kin.division.mode()[0]
        else:                                                             # a district with no LGED map at all
            district = title
            division = title if title in set(own.division) else own.division.iloc[own.distance(home).values.argmin()]
        # LGED draws no maps inside the metropolitan areas; those thanas are small
        city = district in ('Dhaka', 'Chittagong', 'Khulna', 'Rajshahi') and r.geometry.area < 75e6
        rows.append(dict(id='%s/%s/%s' % (slug(division), slug(district), slug(r.shapeName)), name=r.shapeName, district=district,
                         division=division, geometry=g, nomap='thana' if city else 'upazila'))
    return gpd.GeoDataFrame(rows, crs=32646).to_crs(4326)


def shore(job):
    """Upazilas without an outline of their own were padded 1.5 km into empty space so that no sheet lost its edge.
    For cutting, take that padding off again: keep the reference land, plus anything the sheet itself draws outside it."""
    path, cell, land = job
    d = json.loads(gzip.decompress(open(path, 'rb').read()))
    m = lambda g: gpd.GeoSeries(g, crs=4326).to_crs(32646).values
    cell = shapely.make_valid(m([cell])[0])
    keep = [shapely.make_valid(cell.intersection(land))]
    homes = [shapely.geometry.shape(f['geometry']) for f in d['data']['features'] if f['properties']['c'] in ('settlement', 'hq_union', 'char')]
    if homes:
        out = [g for g in shapely.make_valid(m(homes)) if g.within(cell) and not g.within(keep[0])]
        keep += [shapely.union_all(out).buffer(250).intersection(cell)] if out else []
    g = shapely.union_all(keep).buffer(40).buffer(-40)
    g = shapely.MultiPolygon([shapely.Polygon(p.exterior, [h for h in p.interiors if shapely.Polygon(h).area > 1e6]) for p in shapely.get_parts(g) if p.area > 2e5]).intersection(cell)
    return gpd.GeoSeries([polys(g)], crs=32646).to_crs(4326).iloc[0]


def bridges(job):
    """union lines of one upazila: the sheet's own, as far as they still run between two unions, and what is missing"""
    ident, path, cell, areas = job
    d = json.loads(gzip.decompress(open(path, 'rb').read()))
    m = lambda g: gpd.GeoSeries(g, crs=4326).to_crs(32646).values
    own = {c: [shapely.geometry.shape(f['geometry']) for f in d['data']['features'] if f['properties']['c'] == c] for c in ('b_union', 'b_municipal')}
    rim = m([cell])[0].boundary.buffer(45)
    edge = shapely.union_all(shapely.boundary(m(areas))).difference(rim)
    keep = {}
    if own['b_union']:                                                   # what followed the old outline goes
        keep['b_union'] = shapely.union_all(m(own['b_union'])).intersection(edge.buffer(40))
    if own['b_municipal']:
        keep['b_municipal'] = shapely.union_all(m(own['b_municipal'])).intersection(m([cell])[0])
    if keep:
        edge = edge.difference(shapely.union_all(list(keep.values())).buffer(32))
    lines = lambda g, least: [q for q in shapely.get_parts(shapely.line_merge(g)) if q.geom_type == 'LineString' and q.length > least]
    deg = lambda g: [T.coords(q) for q in gpd.GeoSeries(g, crs=32646).to_crs(4326)] if g else []
    return ident, {c: deg(lines(g, 60)) for c, g in keep.items()}, deg(lines(edge, 80))


def main():
    data, partition, unions, adm3, adm2, osm, work, site = sys.argv[1:9]
    clips, admin, nodata = T.territories(data, partition)
    admin['nomap'] = ''
    part = pickle.load(open(partition, 'rb'))[0]
    padded = set(part[part.method != 'own boundary'].src.map(os.path.dirname))
    src = {ident: os.path.dirname(s) for s, ident, *_ in T.U.jobs('', partition, '')}
    land = shapely.union_all(shapely.make_valid(gpd.read_file(adm3).to_crs(32646).geometry.values)).buffer(900).buffer(-840)      # creeks under about 1.8 km count as land
    loose = [i for i in admin.index if src[admin.id[i]] in padded]
    with mp.Pool() as pool:
        for i, g in zip(loose, pool.map(shore, [(clips[admin.id[i]][0], admin.geometry[i], land) for i in loose])):
            if not g.is_empty:
                admin.at[i, 'geometry'] = g
    lost = missing(admin, nodata, adm3, adm2)
    lost = lost[~lost.id.isin(admin.id)]
    un = gpd.read_file(unions)
    off = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'osm_off.json')))
    sheets = admin.copy()                                                  # the land each sheet draws
    with mp.Pool() as pool:
        pickle.dump(dict(admin=admin, lost=lost, unions=un), open(os.path.join(work, 'before.pkl'), 'wb'))      # borders.py judge starts from this
        osm = pd.read_pickle(osm)
        admin, lost, border, bare, sea = borders.fit(admin, lost, nodata, osm, off, pool)
        un = borders.fit_unions(un, admin, pool)
    everything = pd.concat([admin, lost], ignore_index=True)
    un = un.sort_values('upazila', kind='stable').reset_index(drop=True)
    un['uid'] = un.upazila + '~' + (un.groupby('upazila').cumcount() + 1).astype(str)
    root = os.path.join(site, 'areas')
    shutil.rmtree(root, ignore_errors=True)
    def geo(g, m=0):                                                     # rounded to a metre, and still valid
        g = polys(shapely.set_precision(g.simplify(m / 111320) if m else g, 1e-5))
        return shapely.geometry.mapping(shapely.transform(g if len(g.geoms) > 1 else g.geoms[0], lambda a: a.round(5)))


    def save(name, obj):
        p = os.path.join(root, name + '.json'); os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump(obj, open(p, 'w'), separators=(',', ':'), ensure_ascii=False)

    by = dict(list(un.groupby('upazila')))
    index = []
    for r in everything.itertuples():
        parts = by.get(r.id)
        save(r.id, dict(g=geo(r.geometry), parts=[] if parts is None else
             [dict(id=q.uid, name=q.name, kind=q.kind, g=geo(q.geometry)) for q in parts.itertuples()]))
        if parts is not None:
            index += [[q.uid, q.name, dict(union='u', municipality='m').get(q.kind, 'x'), *[round(v, 4) for v in q.geometry.bounds]] for q in parts.itertuples()]
    save('index', index)
    regions = {}
    for col, m in (('district', 6), ('division', 20)):
        regions[col] = T.dissolve(everything, col, 1)
        for name, r in regions[col].iterrows():
            save('%s/%s' % (col, slug(name)), dict(g=geo(polys(r.geometry), m), parts=[]))
    small = regions['district'].geometry.to_crs(32646).simplify(900).to_crs(4326)     # little map of the country
    save('locator', dict(bbox=[round(v, 3) for v in small.total_bounds], districts=[[[[[round(c, 3) for c in xy] for xy in p.exterior.coords]]
         for p in shapely.get_parts(g) if p.geom_type == 'Polygon' and p.area > .0008] for g in small]))
    jobs = [(r.id, clips[r.id][0], r.geometry, list(by[r.id].geometry)) for r in admin.itertuples() if r.id in by]
    with mp.Pool() as pool:
        lines, fill = {}, {}
        for i, keep, out in pool.imap_unordered(bridges, jobs, chunksize=4):
            lines[i], fill[i] = keep, out
    pickle.dump(dict(admin=admin, lost=lost, unions=un[['uid', 'name', 'kind', 'geometry']], sheets=sheets, lines=lines, bridges=fill, regions=regions, border=border, bare=bare, sea=sea, state=osm.geometry[osm.level == '2'].iloc[0]), open(os.path.join(work, 'areas.pkl'), 'wb'))
    print('%d upazilas, %d without an LGED map (%d city thanas), %d unions / municipalities, %d gap pieces' % (
        len(everything), len(lost), (lost.nomap == 'thana').sum(), len(un), sum(map(len, fill.values()))))
    print(lost.groupby(['district', 'nomap']).name.apply(', '.join).to_string())


if __name__ == '__main__':
    main()

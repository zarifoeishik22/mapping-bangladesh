"""Areas people can pick and cut to: upazilas, their unions and municipalities, districts, divisions.

    python build_areas.py UPAZILA_DATA PARTITION.pkl UNIONS.gpkg ADM3.geojson ADM2.geojson WORK SITE

ADM3 / ADM2 are geoBoundaries (CC BY 4.0).  They only supply the upazilas LGED publishes no map for, so that
districts are whole.  Writes SITE/areas/<upazila id>.json, SITE/areas/district|division/<name>.json,
SITE/areas/index.json (search list of unions) and WORK/areas.pkl, which build_tiles.py uses.
"""
import sys, os, re, json, gzip, pickle, shutil, warnings
import multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
warnings.filterwarnings('ignore')
import shapely, pandas as pd, geopandas as gpd
import build_tiles as T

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
    """the parts of the union edges that the sheet leaves open"""
    ident, path, cell, areas = job
    d = json.loads(gzip.decompress(open(path, 'rb').read()))
    lines = [shapely.geometry.shape(f['geometry']) for f in d['data']['features'] if f['properties']['c'] in ('b_union', 'b_municipal')]
    m = lambda g: gpd.GeoSeries(g, crs=4326).to_crs(32646).values
    edge = shapely.union_all(shapely.boundary(m(areas)))
    edge = edge.difference(m([cell])[0].boundary.buffer(45))
    if lines:
        edge = edge.difference(shapely.union_all(m(lines)).buffer(32))
    out = [q for q in shapely.get_parts(shapely.line_merge(edge)) if q.geom_type == 'LineString' and q.length > 80]
    return ident, [T.coords(g) for g in gpd.GeoSeries(out, crs=32646).to_crs(4326)] if out else []


def main():
    data, partition, unions, adm3, adm2, work, site = sys.argv[1:8]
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
    everything = pd.concat([admin, lost], ignore_index=True)
    un = gpd.read_file(unions)
    cells = admin.set_index('id').geometry
    fix = un.upazila.isin(admin.id[loose])                               # unions follow the trimmed outline
    un.loc[fix, 'geometry'] = [polys(g.intersection(cells[u])) for g, u in zip(shapely.make_valid(un.geometry[fix].values), un.upazila[fix])]
    un = un[~un.geometry.is_empty].reset_index(drop=True)
    un['uid'] = un.upazila + '~' + (un.groupby('upazila').cumcount() + 1).astype(str)
    root = os.path.join(site, 'areas')
    shutil.rmtree(root, ignore_errors=True)
    geo = lambda g, m=0: shapely.geometry.mapping(T.coords(g.simplify(m / 111320) if m else g))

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
        regions[col] = T.dissolve(everything, col)
        for name, r in regions[col].iterrows():
            save('%s/%s' % (col, slug(name)), dict(g=geo(polys(r.geometry), m), parts=[]))
    small = regions['district'].geometry.to_crs(32646).simplify(900).to_crs(4326)     # little map of the country
    save('locator', dict(bbox=[round(v, 3) for v in small.total_bounds], districts=[[[[[round(c, 3) for c in xy] for xy in p.exterior.coords]]
         for p in shapely.get_parts(g) if p.geom_type == 'Polygon' and p.area > .0008] for g in small]))
    jobs = [(r.id, clips[r.id][0], r.geometry, list(by[r.id].geometry)) for r in admin.itertuples() if r.id in by]
    with mp.Pool() as pool:
        fill = dict(pool.map(bridges, jobs, chunksize=4))
    pickle.dump(dict(admin=admin, lost=lost, unions=un[['uid', 'name', 'kind', 'geometry']], bridges=fill, regions=regions), open(os.path.join(work, 'areas.pkl'), 'wb'))
    print('%d upazilas, %d without an LGED map (%d city thanas), %d unions / municipalities, %d gap pieces' % (
        len(everything), len(lost), (lost.nomap == 'thana').sum(), len(un), sum(map(len, fill.values()))))
    print(lost.groupby(['district', 'nomap']).name.apply(', '.join).to_string())


if __name__ == '__main__':
    main()

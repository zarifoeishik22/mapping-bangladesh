"""OpenStreetMap base map: our own vector tiles from a Geofabrik "free shapefile" extract.

    python build_osm.py GEOFABRIK_DIR SITE

Writes SITE/osm/{z}/{x}/{y}.pbf (z5-13).  Buildings are left out: they alone would be larger than the whole site.
Nothing is fetched from OpenStreetMap's tile servers, whose rules forbid bulk use.  (c) OpenStreetMap contributors, ODbL.
"""
import sys, os, re, json, shutil, subprocess, tempfile, warnings
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd, geopandas as gpd, shapely
warnings.filterwarnings('ignore')

BANGLA, LATIN = re.compile('[\u0980-\u09ff]'), re.compile('[A-Za-z]')
GREEN = ('forest', 'park', 'grass', 'meadow', 'orchard', 'scrub', 'nature_reserve', 'recreation_ground', 'cemetery', 'heath', 'allotments', 'vineyard')
LAND = {**{k: 'green' for k in GREEN}, 'forest': 'wood', 'nature_reserve': 'wood', 'scrub': 'wood', 'farmland': 'farm', 'farmyard': 'farm',
        'residential': 'built', 'industrial': 'works', 'commercial': 'works', 'retail': 'works', 'quarry': 'works', 'military': 'works'}
ROAD = {'motorway': ('trunk', 5), 'trunk': ('trunk', 5), 'primary': ('primary', 6), 'secondary': ('secondary', 8), 'tertiary': ('tertiary', 10),
        'motorway_link': ('trunk', 11), 'trunk_link': ('trunk', 11), 'primary_link': ('primary', 11), 'secondary_link': ('secondary', 12), 'tertiary_link': ('tertiary', 12),
        'unclassified': ('minor', 12), 'residential': ('minor', 12), 'living_street': ('minor', 12), 'unknown': ('minor', 12), 'pedestrian': ('minor', 12),
        'service': ('path', 13), 'track': ('path', 13), 'path': ('path', 13), 'footway': ('path', 13), 'steps': ('path', 13), 'cycleway': ('path', 13),
        'track_grade1': ('path', 13), 'track_grade2': ('path', 13), 'track_grade3': ('path', 13), 'track_grade4': ('path', 13), 'track_grade5': ('path', 13), 'bridleway': ('path', 13)}
WATERWAY = {'river': ('river', 7), 'canal': ('canal', 11), 'stream': ('stream', 12), 'drain': ('stream', 13)}
PLACE = {'national_capital': ('city', 5), 'city': ('city', 5), 'town': ('town', 7), 'suburb': ('suburb', 11), 'village': ('village', 11),
         'hamlet': ('hamlet', 12), 'locality': ('hamlet', 12), 'island': ('village', 10)}
POI = {'airport': ('o_airport', 6), 'airfield': ('o_airport', 6), 'railway_station': ('o_station', 8), 'railway_halt': ('o_station', 8), 'ferry_terminal': ('o_ferry', 9),
       'bus_station': ('o_bus', 10), 'hospital': ('o_hospital', 11), 'university': ('o_university', 11), 'fire_station': ('o_fire', 11), 'bank': ('o_bank', 13),
       'hindu': ('o_temple', 12), 'buddhist': ('o_pagoda', 12), 'christian': ('o_church', 12), 'christian_catholic': ('o_church', 12), 'christian_anglican': ('o_church', 12),
       'monument': ('o_sight', 12), 'memorial': ('o_sight', 12), 'museum': ('o_sight', 12), 'attraction': ('o_sight', 12), 'archaeological': ('o_sight', 12), 'ruins': ('o_sight', 12)}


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


def write(path, d, layer):
    """newline-delimited features, properties kept short, first zoom in z (see build_tiles.py)"""
    geo = shapely.to_geojson(shapely.set_precision(d.geometry.values, 1e-6, mode='pointwise'))
    cols = [c for c in d.columns if c != 'geometry']
    vals = d[cols].to_dict('records')
    with open(path, 'w') as f:
        for v, g in zip(vals, geo):
            if g:
                f.write('{"type":"Feature","properties":%s,"geometry":%s}\n' % (json.dumps({k: x for k, x in v.items() if x not in ('', 0)}, ensure_ascii=False), g))


def read(src, name, keep=()):
    p = os.path.join(src, 'gis_osm_%s_free_1.shp' % name)
    return gpd.read_file(p, engine='pyogrio', columns=['fclass', 'name', *keep])


def km2(g):
    a = shapely.area(g.geometry.values)
    return a * 111.32 * 110.6 * np.cos(np.radians(shapely.get_y(shapely.centroid(g.geometry.values))))


def by_area(size):
    return np.select([size > 3, size > .6, size > .1, size > .02], [6, 8, 10, 11], 12)


def layer(job):
    src, work, what = job
    if what == 'o_land':
        d = read(src, 'landuse_a'); d = d[d.fclass.isin(LAND)]
        d['c'] = d.fclass.map(LAND); d['z'] = by_area(km2(d)); d = d[['c', 'z', 'geometry']]
    elif what == 'o_water':
        d = read(src, 'water_a'); d['c'] = np.where(d.fclass == 'wetland', 'wet', 'water'); d['z'] = by_area(km2(d)); d = d[['c', 'z', 'geometry']]
    elif what == 'o_road':
        d = read(src, 'roads', ('bridge',)); d = d[d.fclass.isin(ROAD)]
        d['c'] = d.fclass.map(lambda k: ROAD[k][0]); d['z'] = d.fclass.map(lambda k: ROAD[k][1])
        d['n'], d['b'] = names(d.name); d = d[['c', 'z', 'n', 'b', 'geometry']]
    elif what == 'o_rail':
        d = read(src, 'railways'); d['c'] = np.where(d.fclass == 'subway', 'metro', 'rail'); d['z'] = 7; d = d[['c', 'z', 'geometry']]
    elif what == 'o_waterway':
        d = read(src, 'waterways'); d = d[d.fclass.isin(WATERWAY)]
        d['c'] = d.fclass.map(lambda k: WATERWAY[k][0]); d['z'] = d.fclass.map(lambda k: WATERWAY[k][1])
        d['n'], d['b'] = names(d.name.replace('riviere', '')); d = d[['c', 'z', 'n', 'b', 'geometry']]
    elif what == 'o_place':
        d = read(src, 'places', ('population',)); d = d[d.fclass.isin(PLACE) & d.name.notna()]
        d['c'] = d.fclass.map(lambda k: PLACE[k][0]); d['z'] = d.fclass.map(lambda k: PLACE[k][1])
        d['r'] = -d.population.fillna(0).astype(int); d['n'], d['b'] = names(d.name); d = d[['c', 'z', 'r', 'n', 'b', 'geometry']]
    elif what == 'o_poi':
        parts = [read(src, n) for n in ('pois', 'pois_a', 'transport', 'transport_a', 'pofw', 'pofw_a')]
        d = pd.concat(parts).sort_values('name'); d = d[d.fclass.isin(POI)]          # named ones first
        d['geometry'] = shapely.point_on_surface(d.geometry.values)
        d['c'] = d.fclass.map(lambda k: POI[k][0]); d['z'] = d.fclass.map(lambda k: POI[k][1])
        # the same place is often mapped both as a point and as an outline
        cell = pd.DataFrame(dict(c=d.c, x=(d.geometry.x / .0015).round(), y=(d.geometry.y / .0015).round()))
        d = d[~cell.duplicated().values]
        d['n'], d['b'] = names(d.name); d = d[['c', 'z', 'n', 'b', 'geometry']]
    path = os.path.join(work, what + '.geojsonl')
    write(path, d, what)
    return what, path, len(d)


def main():
    src, site = sys.argv[1:3]
    work = tempfile.mkdtemp()
    todo = ['o_road', 'o_water', 'o_land', 'o_waterway', 'o_poi', 'o_place', 'o_rail']
    with ProcessPoolExecutor(3) as pool:
        done = list(pool.map(layer, [(src, work, w) for w in todo]))
    print({w: n for w, _, n in done}, flush=True)
    by_zoom = json.dumps({'*': ['any'] + [['all', ['==', 'z', z], ['>=', '$zoom', z]] for z in range(5, 14)]})
    out = os.path.join(site, 'osm')
    shutil.rmtree(out, ignore_errors=True)
    subprocess.run([os.environ.get('TIPPECANOE', 'tippecanoe'), '-q', '-f', '-Z5', '-z13', '-r1', '-pf', '-pC', '--drop-densest-as-needed', '-M', '600000',
                    '--coalesce', '--reorder', '-j', by_zoom, '-e', out] + [a for w, p, _ in done for a in ('-L', '%s:%s' % (w, p))], check=True)
    os.remove(os.path.join(out, 'metadata.json'))
    shutil.rmtree(work)


if __name__ == '__main__':
    main()

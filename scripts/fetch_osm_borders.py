"""Every administrative area of Bangladesh from OpenStreetMap, as one table.

    python fetch_osm_borders.py OUT.pkl

The free Geofabrik shapefiles leave boundaries out, so this reads them from the planet file itself (about 90 GB) without
downloading it: the file is sorted by type and id, and only the blocks that hold the wanted relations, ways and nodes
are fetched with range requests (about 5 minutes, 3 GB).  Needs pyosmium for decoding.
OUT.pkl: GeoDataFrame with id, level (2 country, 4 division, 5 district, 6 upazila, 8 union), name, en, bn, geometry.
(c) OpenStreetMap contributors, ODbL.
"""
import sys, os, re, struct, tempfile, time, zlib
from concurrent.futures import ThreadPoolExecutor
import numpy as np, osmium, shapely, geopandas as gpd, urllib3

URL = os.environ.get('PLANET', 'https://s3.amazonaws.com/osm-pds/planet-latest.osm.pbf')
COUNTRY = 184640                                                       # relation: Bangladesh
MARK, BANGLA = b'\x0a\x07OSMData', re.compile('[\u0980-\u09ff]')
how = dict(maxsize=32, block=True, retries=urllib3.Retry(6, backoff_factor=.5, status_forcelist=[429, 500, 502, 503, 504]), timeout=urllib3.Timeout(connect=20, read=60))
if os.environ.get('SSL_CERT_FILE'):
    how['ca_certs'] = os.environ['SSL_CERT_FILE']
web = urllib3.ProxyManager(os.environ['HTTPS_PROXY'], **how) if os.environ.get('HTTPS_PROXY') else urllib3.PoolManager(**how)
pool = ThreadPoolExecutor(32)


# ---------- just enough protobuf to walk through the file's blocks
def get(at, n):
    r = web.request('GET', URL, headers={'Range': 'bytes=%d-%d' % (at, at + n - 1)})
    if r.status != 206:
        raise OSError('%s answered %d' % (URL, r.status))
    return r.data


def varint(b, i):
    v = s = 0
    while True:
        c = b[i]; i += 1; v |= (c & 127) << s
        if c < 128:
            return v, i
        s += 7


def fields(b):
    i = 0
    while i < len(b):
        t, i = varint(b, i)
        if t & 7 == 0:
            v, i = varint(b, i)
        else:
            n, i = varint(b, i) if t & 7 == 2 else ({5: 4, 1: 8}[t & 7], i)
            v = b[i:i + n]; i += n
        yield t >> 3, v


def head(b, p):
    """the block at b[p:] -> where its data starts, and its size"""
    n = struct.unpack('>I', b[p:p + 4])[0]
    return None if n > 200 or p + 4 + n > len(b) else (p + 4 + n, dict(fields(b[p + 4:p + 4 + n])).get(3))


def first(blob):
    """(0 node / 1 way / 2 relation, first id) of a block"""
    d = dict(fields(blob)); raw = zlib.decompress(d[3]) if 3 in d else d[1]
    zigzag = lambda v: (v >> 1) ^ -(v & 1)
    for f, g in fields(raw):
        if f != 2:
            continue
        for k, v in fields(g):
            if k == 2:
                return 0, zigzag(varint(next(x for q, x in fields(v) if q == 1), 0)[0])
            if k in (3, 4):
                return k - 2, next(x for q, x in fields(v) if q == 1)
            if k == 1:
                return 0, zigzag(next(x for q, x in fields(v) if q == 1))


def scan(job):
    """the whole blocks inside [at, at + span): (start, end, type, first id); aligned: a block starts exactly at `at`"""
    at, span, aligned = job
    b, p, out = get(at, span), 0, []
    if not aligned:
        p = b.find(MARK)
        while p < 4 or not head(b, p - 4):
            if p < 0:
                if len(b) > 40_000_000:
                    return out
                n = len(b) - 40; b += get(at + len(b), span); p = b.find(MARK, n)
            else:
                p = b.find(MARK, p + 1)
        p -= 4
    while p + 200 < len(b):
        q, size = head(b, p)
        if q + size > len(b):
            if out:
                break
            b += get(at + len(b), q + size - len(b))
        out.append((at + p, at + q + size, *first(b[q:q + size]))); p = q + size
    return out


def find(kind, ids, lo, hi, span):
    """the blocks holding these ids: guess by interpolation, many guesses per round"""
    ids, known = np.array(sorted(ids)), {}
    def add(results):
        for rows in results:
            for a, e, k, i in rows:
                known[a] = (e, i if k == kind else -1 if k < kind else 1 << 62)
    add(pool.map(scan, [(int(lo + (hi - lo) * i / 400), span, False) for i in range(400)]))
    for r in range(60):
        off = np.array(sorted(known)); end = np.array([known[a][0] for a in off]); key = np.array([known[a][1] for a in off])
        j = np.clip(np.searchsorted(key, ids, 'right') - 1, 0, len(off) - 2)
        done = end[j] == off[j + 1]
        if done.all():
            break
        w, g = ids[~done], j[~done]
        gap, k0, k1 = off[g + 1] - end[g], key[g].astype(float), np.minimum(key[g + 1], ids[-1] * 1.02 + 1).astype(float)
        part = np.clip((w - k0) / np.maximum(k1 - k0, 1), 0, 1) if r % 3 < 1 else np.full(len(w), .5)
        at = np.maximum(np.minimum(end[g] + (part * gap).astype(np.int64) - span // 2, off[g + 1] - span // 2), end[g])
        at = np.where((gap <= 3 * span) | (r % 3 == 2) | (at <= end[g] + span // 4), end[g], at)
        jobs = {}
        for a, x in zip(at.tolist(), g.tolist()):
            s = a == end[x]
            jobs.setdefault((x, (a - int(end[x])) // span), (a, int(min(3 * span if s else span, off[x + 1] - a + 400)), bool(s)))
        add(pool.map(scan, jobs.values()))
    return [(int(off[x]), int(end[x])) for x in sorted(set(j.tolist()))]


def fetch(blocks, path, header):
    """write these blocks as a small .osm.pbf"""
    runs = []
    for a, e in blocks:
        if runs and a - runs[-1][1] <= 300_000 and e - runs[-1][0] <= 8_000_000:
            runs[-1][1] = e; runs[-1][2].append((a, e))
        else:
            runs.append([a, e, [(a, e)]])
    with open(path, 'wb') as f:
        f.write(header)
        for (a, _, rows), b in zip(runs, pool.map(lambda r: get(r[0], r[1] - r[0]), runs)):
            for s, e in rows:
                f.write(b[s - a:e - a])


def border(lo, hi, kind):
    """where the blocks of a type start"""
    while hi - lo > 3_000_000:
        mid = (lo + hi) // 2
        at, _, k, _ = scan((mid, 400_000, False))[0]
        lo, hi = (lo, mid) if k >= kind else (at, hi)
    rows = scan((lo, 400_000, False))
    while True:
        for a, e, k, _ in rows:
            if k >= kind:
                return a
        rows = scan((e, 400_000, True))


def main():
    t, work = time.time(), tempfile.mkdtemp()
    say = lambda *x: print(*x, '%d s' % (time.time() - t), flush=True)
    size = int(web.request('HEAD', URL).headers['Content-Length'])
    b = get(0, 65536); n = struct.unpack('>I', b[:4])[0]
    header = b[:4 + n + dict(fields(b[4:4 + n]))[3]]
    rel = border(int(size * .9), size, 2); way = border(int(size * .5), rel, 1)
    say('nodes to %d, ways to %d, relations to %d' % (way, rel, size))
    path = lambda x: os.path.join(work, x + '.osm.pbf')
    step = 16_000_000
    with open(path('rel'), 'wb') as f, ThreadPoolExecutor(12) as few:
        f.write(header)
        for b in few.map(lambda a: get(a, min(step, size - a)), range(rel, size, step)):
            f.write(b)
    R = {r.id: (dict(r.tags), [(m.type, m.ref, m.role) for m in r.members])
         for r in osmium.FileProcessor(path('rel'), osmium.osm.RELATION).with_filter(osmium.filter.TagFilter(('boundary', 'administrative')))}
    tree, todo = {COUNTRY}, [COUNTRY]
    while todo:
        for kind, ref, _ in R[todo.pop()][1]:
            if kind == 'r' and ref in R and ref not in tree:
                tree.add(ref); todo.append(ref)
    pick = tree | {i for i, (g, _) in R.items() if BANGLA.search(g.get('name', '')) and g.get('admin_level') in ('5', '6', '7', '8', '9', '10')}
    ids = sorted({ref for i in pick for kind, ref, _ in R[i][1] if kind == 'w'})
    say('%d areas, %d ways' % (len(pick), len(ids)))
    fetch(find(1, ids, way, rel, 600_000), path('way'), header)
    W = {w.id: [n.ref for n in w.nodes] for w in osmium.FileProcessor(path('way'), osmium.osm.WAY).with_filter(osmium.filter.IdFilter(ids))}
    ids = np.unique(np.concatenate([np.array(r) for r in W.values()]))
    say('%d nodes' % len(ids))
    fetch(find(0, ids, 0, way, 220_000), path('node'), header)
    N = {x.id: (x.lon, x.lat) for x in osmium.FileProcessor(path('node'), osmium.osm.NODE).with_filter(osmium.filter.IdFilter(ids.tolist()))}
    say('%d found' % len(N))

    line = {i: shapely.linestrings([N[x] for x in r]) for i, r in W.items() if len(r) > 1}
    def area(members, roles):
        l = [line[ref] for kind, ref, role in members if kind == 'w' and ref in line and (role or 'outer') in roles]
        return shapely.union_all(shapely.get_parts(shapely.polygonize([shapely.node(shapely.union_all(l))]))) if l else shapely.Polygon()
    rows = [dict(id=i, level=R[i][0].get('admin_level'), name=R[i][0].get('name'), en=R[i][0].get('name:en'), bn=R[i][0].get('name:bn'),
                 geometry=shapely.make_valid(area(R[i][1], ('outer',)).difference(area(R[i][1], ('inner',))))) for i in sorted(pick)]
    d = gpd.GeoDataFrame(rows, crs=4326)
    state = d.geometry[d.id == COUNTRY].iloc[0]
    d = d[shapely.area(shapely.intersection(d.geometry.values, state)) > .5 * shapely.area(d.geometry.values)].reset_index(drop=True)
    d.to_pickle(sys.argv[1])
    say('written: areas by level %s' % d.level.value_counts().to_dict())
    os._exit(0)                                                          # the download threads never end by themselves


if __name__ == '__main__':
    main()

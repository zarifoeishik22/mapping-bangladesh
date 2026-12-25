"""
extract_map.py - turn one georeferenced LGED GeoPDF into classified GIS features.

Output coordinate system: WGS 84 (EPSG:4326).  LGED coordinates are on the Everest 1937 /
Gulshan 303 datum (see docs/METHOD.md for the evidence), so lon/lat recovered from the PDF
are passed through EPSG:4682 -> EPSG:4326.

Feature classes returned by extract(): roads, boundaries, rivers, rivers_wide, waterbodies,
railways, embankments, settlements, points, labels.
"""
import re
import math
import collections

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon, Point, box
from shapely.ops import unary_union
from shapely import STRtree
from pyproj import Transformer

import lged_vec as L

# ----------------------------------------------------------------------------
# Style tables (derived from the maps' own legends + survey of 73 maps, see docs/METHOD.md)
# ----------------------------------------------------------------------------
def _k(rgb, w):
    return (tuple(round(v, 2) for v in rgb), round(w, 2))


# solid colored roads (layers rdl*/rdsurface*): (colour, width) -> (class, surface)
ROAD_SOLID = {
    _k((1, 0, 0), 1.44): ("upazila", "pucca"),
    _k((1, 0.75, 0), 1.44): ("upazila", "katcha"),
    _k((0, 0.51, 1), 1.2): ("union", "pucca"),
    _k((0, 1, 0), 1.2): ("union", "katcha"),
}
# dashed village roads: pre-segmented dashes that must be stitched
ROAD_DASH = {
    _k((0.66, 0, 0.9), 0.96): ("village_a", "pucca"),
    _k((0.9, 0, 0), 0.96): ("village_a", "katcha"),
    _k((0, 0.3, 0.66), 0.96): ("village_b", "pucca"),
    _k((0.3, 0.9, 0), 0.96): ("village_b", "katcha"),
    _k((0.01, 0.86, 0), 0.96): ("village_b", "katcha"),
}
# black roads in layer rdl*: width -> class (thicker = higher class; inferred from legend order)
ROAD_BLACK = {3.12: "national", 1.92: "regional", 1.44: "zila"}
# admin boundary: black dash width -> type
BOUNDARY_W = {1.44: "district", 1.2: "upazila", 0.72: "union", 0.48: "municipal"}

DASH_LINK = 2.8  # pt: max gap between consecutive dashes of one road
BOUNDARY_LINK = 7.0

CYAN_RIVER = {(0, 1, 1), (0.11, 0.67, 0.8), (0.5, 0.98, 1), (0, 0.51, 1), (0.48, 0.71, 0.96)}
SETTLE = (1, 0.89, 0.84)
CHAR_FILL = (0.82, 0.82, 0.82)
WIDE_RIVER_FILL = {(0.5, 0.98, 1), (0.64, 0.98, 1), (0.5, 1, 1), (0.46, 1, 1)}
HALO = (1, 1, 0.75)

# marker symbols: frozenset of (font, hex, fill-rgb) -> class.  Matching is done on
# (font, hex) with colour only where it disambiguates.
def S(font, hx, rgb):
    return (font, hx, tuple(round(v, 2) for v in rgb))


SYMBOLS = [
    # (required glyph sig set, class, label)
    ({("ESRIGeometricSymbols", "24", (1.0, 0.98, 0.76)), ("ESRIGeometricSymbols", "54", (0, 0, 0))}, "mosque", "Mosque"),
    ({("ESRIGeometricSymbols", "54", (0, 0, 0))}, "_t54", ""),  # resolved by 24-colour below
    ({("ESRIGeometricSymbols", "23", (0, 1, 0)), ("ESRIGeometricSymbols", "53", (0, 0, 0))}, "growth_centre", "Growth Centre"),
    ({("ESRIGeometricSymbols", "23", (1, 0, 0)), ("ESRIGeometricSymbols", "59", (0, 0, 0))}, "upazila_hq", "Upazila HQ"),
    ({("ESRIGeometricSymbols", "25", (1, 0, 0)), ("ESRIGeometricSymbols", "5b", (0, 0, 0))}, "district_hq", "District HQ"),
]
LETTER = {"7a": "primary_school", "7c": "high_school", "79": "madrasa", "7b": "college"}


def _geo24(col):
    if col[0] > 0.9 and col[1] < 0.2:
        return "union_hq"
    if col[1] > 0.9 and col[0] < 0.2:
        return "rural_market"
    return "mosque"


def classify_symbol(sigs):
    """sigs: set of (font, hex, rgb).  Returns (class, note)."""
    fonts = {(f, h) for f, h, _ in sigs}
    col = {(f, h): c for f, h, c in sigs}
    if ("ESRIGeometricSymbols", "24") in fonts:
        return _geo24(col[("ESRIGeometricSymbols", "24")]), ""
    if ("ESRIGeometricSymbols", "53") in fonts:
        return "growth_centre", ""
    if ("ESRIGeometricSymbols", "59") in fonts:
        return "upazila_hq", ""
    if ("ESRIGeometricSymbols", "5b") in fonts:
        return "district_hq", ""
    for h, cls in LETTER.items():
        if ("ESRI-New", h) in fonts:
            return cls, ""
    if ("ESRI-New", "78") in fonts and ("ESRI-New", "25") in fonts:
        # legend labels this 'Community Clinic' but there is ~1 per upazila => upazila health complex
        return "upazila_health_complex", "legend labels this Community Clinic"
    if ("ESRI-New", "5e") in fonts or ("ESRI-New", "25") in fonts:
        return "family_welfare_centre", ""
    if ("ESRIDefaultMarker", "47") in fonts or ("ESRICartography", "d1") in fonts:
        # legend says Upazila Health Complex; but dozens per upazila + layer 'Community Clinic'
        return "community_clinic", "legend labels this Upazila Health Complex"
    if ("ESRIDefaultMarker", "23") in fonts and ("ESRIDefaultMarker", "2a") in fonts:
        return "rural_market", ""
    if ("ESRICartography", "fe") in fonts:
        return "post_office", ""
    if ("ESRICartography", "63") in fonts:
        return "police_station", ""
    if ("ESRICartography", "e0") in fonts:
        return "ashrayan_or_other", ""
    if ("ESRI-New", "23") in fonts:
        return "education_unspecified", "school marker without a type letter"
    return "unknown_symbol", ";".join("%s:%s" % (f, h) for f, h, _ in sorted(sigs))


# glyph ink-centre offset from text origin, in em (measured from the embedded fonts; 0.34 assumed
# for the non-embedded ESRIGeometricSymbols which follow the same design grid)
GLYPH_CENTER = {
    ("ESRICartography", "fe"): (0.284, 0.355),
    ("ESRICartography", "63"): (0.151, 0.354),
    ("ESRICartography", "e0"): (0.350, 0.309),
    ("ESRIDefaultMarker", "47"): (0.350, 0.351),
    ("ESRIHazardousMaterials", "7d"): (0.274, 0.315),
}
DEFAULT_CENTER = (0.34, 0.34)


# ----------------------------------------------------------------------------
def fam(layer):
    n = re.sub(r"\d+", "", (layer or "").lower())
    n = n.replace(".shp", "").strip(" _-")
    if "adb" in n or n in ("ab", "administrativeboundary") or n.startswith(("ab ", "administrative")):
        return "adb"
    if n.startswith(("rdl", "rdsurface", "rd surface")):
        return "road"
    if "hor" in n.split() or n.startswith(("hor", "wbd", "waterbod", "wb")) or n.startswith("rdm hor"):
        return "water"
    if "riv" in n or n.startswith(("khal", "khl", "canal", "smallriver")):    # also sad_riv, dakriv, rdm_riv
        return "river"
    if "emb" in n or n.startswith("em_"):
        return "emb"
    if n.startswith(("rly", "railway")):
        return "rly"
    if n.startswith("set") or n.startswith("sel"):
        return "set"
    if n.startswith("graticule"):
        return "graticule"
    if "chr" in n or n.startswith("char"):
        return "chr"
    return n or "other"


def _rgb2(c):
    return tuple(round(v, 2) for v in c)


def _bbox_of(path):
    pts = [q for sp, _ in path["subpaths"] for q in sp]
    xs = [q[0] for q in pts]
    ys = [q[1] for q in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _plen(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def stitch(chains_src, thr):
    """chains_src: list of (idx, pts) in stream order.  Returns list of merged point lists.
    A dash joins the open chain whose end is within `thr` of the dash start (or end -> reversed)."""
    open_chains = []  # each: list of pts
    done = []
    for _, pts in chains_src:
        placed = False
        # try most recent chains first (dashes of one feature are consecutive in the stream)
        for ch in reversed(open_chains[-6:]):
            if math.dist(ch[-1], pts[0]) <= thr:
                ch.extend(pts)
                placed = True
                break
            if math.dist(ch[-1], pts[-1]) <= thr:
                ch.extend(reversed(pts))
                placed = True
                break
        if not placed:
            open_chains.append(list(pts))
            if len(open_chains) > 40:
                done.append(open_chains.pop(0))
    return done + open_chains


def _valid_poly(coords):
    try:
        g = shapely.make_valid(Polygon(coords))
    except Exception:
        return None
    if g.is_empty:
        return None
    polys = [p for p in shapely.get_parts(g) if p.geom_type == "Polygon"]
    return unary_union(polys) if polys else None


def build_polygons(path, minarea=0.5):
    """Rebuild polygon(s) from a filled/closed path using even-odd on its rings."""
    polys = []
    for sp, closed in path["subpaths"]:
        if len(sp) >= 3:
            pts = sp if sp[0] == sp[-1] else sp + [sp[0]]
            if len(pts) >= 4:
                g = _valid_poly(pts)
                if g is not None and g.area >= minarea:
                    polys.append(g)
    if not polys:
        return []
    acc = polys[0]
    for p in polys[1:]:
        try:
            acc = acc.symmetric_difference(p)  # even-odd
        except Exception:
            acc = unary_union([acc, p])
    return [acc] if not acc.is_empty else []


# ----------------------------------------------------------------------------
class Georef:
    def __init__(self, doc):
        self.geo = L.read_georef(doc)
        if not self.geo:
            raise ValueError("not a GeoPDF")
        self.fn, self.frame, self.info = L.build_transform(self.geo)
        ell = re.search(r"\+a=\S+ \+rf=\S+", self.geo["proj4"]).group(0)
        self.inv = Transformer.from_crs(self.geo["proj4"], "+proj=longlat %s +no_defs" % ell, always_xy=True)
        self.shift = Transformer.from_crs("EPSG:4682", "EPSG:4326", always_xy=True)
        x1, y1, x2, y2 = self.geo["bbox"]
        self.x0, self.x1_ = sorted([x1, x2])
        self.y0, self.y1_ = sorted([y1, y2])
        self.frame_box = box(self.x0, self.y0, self.x1_, self.y1_)

    def inframe(self, x, y):
        return self.x0 <= x <= self.x1_ and self.y0 <= y <= self.y1_

    def to_wgs84(self, geom):
        """page-coordinate shapely geometry -> WGS84 lon/lat geometry."""
        def f(xy):
            x = self.info["scale_x"] * xy[:, 0] + (self.fn(0, 0)[0])
            y = self.info["scale_y"] * xy[:, 1] + (self.fn(0, 0)[1])
            lon, lat = self.inv.transform(x, y)
            lon, lat = self.shift.transform(lon, lat)
            return np.column_stack([lon, lat])

        return shapely.transform(geom, f)


# ----------------------------------------------------------------------------
_SKIP_LABEL = re.compile(r"^(UPAZILA|DISTRICT|DIVISION|THANA|To |From |INDIA|MYANMAR|BAY OF|SCALE|N$)", re.I)


def assemble_labels(G, texts):
    """Join per-character / per-word text runs into label strings (English place names, road IDs)."""
    runs = []
    for t in texts:
        f = t["font"] or ""
        if f.startswith("ESRI") or not t["raw"] or not G.inframe(t["x"], t["y"]):
            continue
        try:
            s = t["raw"].decode("latin1")
        except Exception:
            continue
        if not s.strip("\x00 "):
            runs.append(dict(t, s=" "))
            continue
        runs.append(dict(t, s=s))
    labels = []
    # horizontal text: group by baseline, chain by gap
    horiz = [r for r in runs if abs(r["angle"]) < 2]
    by = collections.defaultdict(list)
    for r in horiz:
        by[(r["font"], round(r["size"], 1), round(r["y"] * 2) / 2)].append(r)
    for (font, size, y), v in by.items():
        v.sort(key=lambda r: r["x"])
        cur = [v[0]]
        def flush(c):
            txt = "".join(r["s"] for r in c).strip()
            if txt:
                x1 = c[-1]["x"] + len(c[-1]["s"]) * 0.55 * size
                fl = c[0]["fill"]
                labels.append(dict(text=re.sub(r"\s+", " ", txt), x=(c[0]["x"] + x1) / 2, y=y + 0.3 * size, size=size, angle=0.0,
                                   x0=c[0]["x"], x1=x1, y0=y - 0.25 * size, y1=y + 0.95 * size, font=font,
                                   blue=bool(fl[2] > 0.8 and fl[0] < 0.2 and fl[1] < 0.2)))
        for r in v[1:]:
            end = cur[-1]["x"] + len(cur[-1]["s"]) * 0.55 * size
            if r["x"] - end <= 0.9 * size:
                cur.append(r)
            else:
                flush(cur)
                cur = [r]
        flush(cur)
    # rotated text: cluster single characters by proximity, order along principal axis
    rot = [r for r in runs if abs(r["angle"]) >= 2 and r["s"].strip()]
    n = len(rot)
    parent = list(range(n))
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    if n:
        pts = [Point(r["x"], r["y"]) for r in rot]
        tr = STRtree(pts)
        for i, r in enumerate(rot):
            for j in tr.query(pts[i].buffer(1.7 * r["size"])):
                if j != i and rot[j]["font"] == r["font"] and abs(rot[j]["size"] - r["size"]) < 0.3 and abs(rot[j]["angle"] - r["angle"]) < 6:
                    parent[find(i)] = find(j)
        groups = collections.defaultdict(list)
        for i in range(n):
            groups[find(i)].append(rot[i])
        for g in groups.values():
            ang = sorted(r["angle"] for r in g)[len(g) // 2]
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            g.sort(key=lambda r: r["x"] * ca + r["y"] * sa)
            txt = "".join(r["s"] for r in g).strip()
            if txt:
                labels.append(dict(text=txt, x=sum(r["x"] for r in g) / len(g), y=sum(r["y"] for r in g) / len(g), size=g[0]["size"],
                                   angle=ang, x0=min(r["x"] for r in g), x1=max(r["x"] for r in g), y0=min(r["y"] for r in g),
                                   y1=max(r["y"] for r in g), font=g[0]["font"], blue=False))
    return labels


NAMED = {"growth_centre", "rural_market", "union_hq", "upazila_hq", "district_hq"}


def name_points(points, labels):
    """Greedy nearest-label naming of HQ / market / growth-centre symbols.  Adds name + name_d (pt)."""
    cands = [l for l in labels if abs(l["angle"]) < 2 and 3 <= len(l["text"]) <= 40 and not _SKIP_LABEL.match(l["text"]) and not l["text"].replace(" ", "").isdigit() and l["size"] >= 5]
    pairs = []
    for i, (g, a) in enumerate(points):
        if a["fclass"] not in NAMED:
            continue
        for k, l in enumerate(cands):
            if l["blue"] != (a["fclass"] in ("upazila_hq", "district_hq")):
                continue  # blue labels name the upazila/district HQ only
            dx = max(l["x0"] - g.x, 0, g.x - l["x1"])
            dy = max(l["y0"] - g.y, 0, g.y - l["y1"])
            d = math.hypot(dx, dy)
            if d <= (35 if a["fclass"] in ("upazila_hq", "district_hq") else 9):
                pairs.append((d, i, k))
    pairs.sort()
    usedp, usedl = set(), set()
    for d, i, k in pairs:
        if i in usedp or k in usedl:
            continue
        usedp.add(i)
        usedl.add(k)
        points[i][1]["name"] = cands[k]["text"]
        points[i][1]["name_d"] = round(d, 1)


# ----------------------------------------------------------------------------
def extract(doc):
    page = doc[0]
    G = Georef(doc)
    paths, texts = L.parse_page(doc, page)
    fb = G.frame_box

    out = collections.defaultdict(list)  # class -> list of (geom_page, attrs)
    stats = collections.Counter()

    # ---- split paths
    dash_buckets = collections.defaultdict(list)  # (cls,surface)-> [(idx, pts)]
    bdash = collections.defaultdict(list)  # width -> [(idx, pts)]
    halos = []
    black_adb_pts = []
    for idx, x in enumerate(paths):
        b = _bbox_of(x)
        if b[2] < G.x0 or b[0] > G.x1_ or b[3] < G.y0 or b[1] > G.y1_:
            continue  # outside the map frame (legend, title block)
        f = fam(x["layer"])
        paint = x["paint"]
        col = _rgb2(x["stroke"] if paint in ("S", "B") else x["fill"])
        w = round(x["width"], 2)
        lay = x["layer"]
        sp0 = x["subpaths"][0][0]

        if paint == "S":
            kk = (col, w)
            if f == "graticule":
                continue
            # --- roads
            if kk in ROAD_DASH and f not in ("adb", "graticule", "river", "water"):
                for sp, _ in x["subpaths"]:
                    dash_buckets[ROAD_DASH[kk]].append((idx, sp))
                continue
            if kk in ROAD_SOLID and f not in ("adb", "graticule", "river", "water"):
                cls, surf = ROAD_SOLID[kk]
                for sp, _ in x["subpaths"]:
                    if len(sp) >= 2:
                        out["roads"].append((LineString(sp), dict(rclass=cls, surface=surf, layer=lay)))
                continue
            if (f == "road" or lay.lower().startswith("rdm")) and col == (0, 0, 0) and w in ROAD_BLACK:
                for sp, _ in x["subpaths"]:
                    if len(sp) >= 2:
                        out["roads"].append((LineString(sp), dict(rclass=ROAD_BLACK[w], surface="pucca", layer=lay)))
                continue
            # --- admin boundaries
            if f == "adb":
                if col == HALO:
                    for sp, _ in x["subpaths"]:
                        if len(sp) >= 2:
                            halos.append(sp)
                    continue
                if col == (0, 0, 0) and w in BOUNDARY_W:
                    for sp, _ in x["subpaths"]:
                        bdash[w].append((idx, sp))
                    continue
            # --- hydrography
            if f == "river" and col in CYAN_RIVER:
                for sp, _ in x["subpaths"]:
                    if len(sp) >= 2:
                        out["rivers"].append((LineString(sp), dict(layer=lay)))
                continue
            if f == "water" and col in CYAN_RIVER:
                for sp, closed in x["subpaths"]:
                    if len(sp) >= 4 and sp[0] == sp[-1] and w <= 0.3:
                        pg = _valid_poly(sp)
                        if pg is not None:
                            out["waterbodies"].append((pg, dict(layer=lay)))
                continue
            # --- railway: grey base line
            if f == "rly" and col in ((0.51, 0.51, 0.51), (0.31, 0.31, 0.31)):
                for sp, _ in x["subpaths"]:
                    if len(sp) >= 2:
                        out["railways"].append((LineString(sp), dict(layer=lay)))
                continue
            # --- embankment (skip the tiny tick marks)
            if f == "emb" and col == (0.41, 0.41, 0.41):
                for sp, _ in x["subpaths"]:
                    if len(sp) >= 2 and _plen(sp) >= 8:
                        out["embankments"].append((LineString(sp), dict(layer=lay)))
                continue
            if (f == "rly" and col == (1, 1, 1)) or (col == (0.11, 0.67, 0.8) and w == 0.48):
                continue  # railway white sleepers / water-body hatch lines: intentionally ignored
            stats["unclassified_stroke %s %s %s" % (f, col, w)] += 1
        else:  # fills ('F' fill only, 'B' fill + stroke): judge by the FILL colour
            fcol = _rgb2(x["fill"])
            if max(abs(a - b) for a, b in zip(fcol, SETTLE)) <= 0.035 and f not in ("road", "adb", "graticule"):
                for pg in build_polygons(x):
                    out["settlements"].append((pg, dict(layer=lay)))
                continue
            if f.startswith("dpe") and b[2] - b[0] < 8 and b[3] - b[1] < 8:
                # a few sheets mark schools with a plain dot instead of a lettered symbol
                out["points"].append((Point((b[0] + b[2]) / 2, (b[1] + b[3]) / 2),
                                      dict(fclass="education_unspecified", note="school dot", layer=lay)))
                continue
            if f in ("river", "chr") and (fcol == CHAR_FILL or fcol in ((0.88, 0.88, 0.88), (0.9, 0.9, 0.9))):
                for pg in build_polygons(x):
                    out["chars"].append((pg, dict(layer=lay)))
                continue
            if f == "river" and fcol in WIDE_RIVER_FILL:
                for pg in build_polygons(x):
                    out["rivers_wide"].append((pg, dict(layer=lay)))
                continue
            stats["unclassified_fill %s %s" % (f, fcol)] += 1

    # ---- stitch dashed roads
    for (cls, surf), items in dash_buckets.items():
        for pts in stitch(items, DASH_LINK):
            if len(pts) >= 2:
                out["roads"].append((LineString(pts), dict(rclass=cls, surface=surf, layer="dashed")))

    # ---- boundaries: geometry from the continuous halo lines, type from the black dash pattern on top.
    # width 0.72 = union, 0.48 = municipal, 1.2 = dash rhythm: 2 dots between dashes -> upazila,
    # 3 -> district, 4 -> division (verified on Monohardi: districts border Kishoreganj/Gazipur).
    hazard = [(t["x"], t["y"]) for t in texts if t["font"] == "ESRIHazardousMaterials"]
    if halos:
        hl = [LineString(h) for h in halos]
        tree = STRtree(hl)
        per = collections.defaultdict(list)
        for w_, items in bdash.items():
            for _, pts in items:
                mid = Point(pts[len(pts) // 2])
                i = tree.nearest(mid)
                if hl[i].distance(mid) < 2.0:
                    per[i].append((hl[i].project(mid), w_, _plen(pts)))
        hz_tree = STRtree([Point(h) for h in hazard]) if hazard else None
        for i, h in enumerate(hl):
            btype, cyc = "unknown", None
            v = sorted(per.get(i, []))
            if v:
                wc = collections.Counter(w_ for _, w_, _ in v)
                w_ = wc.most_common(1)[0][0]
                if w_ == 0.72:
                    btype = "union"
                elif w_ == 0.48:
                    btype = "municipal"
                elif w_ == 1.44:
                    btype = "district"
                else:
                    toks = "".join("L" if l >= 7.0 else "S" if 5.0 <= l < 7.0 else "D" if l < 3.4 else "x" for _, ww, l in v if ww == w_)
                    ds = [len(m.group(1) or m.group(2)) for m in re.finditer(r"L(D{2,5})S|S(D{2,5})L", toks)]
                    if ds:
                        cyc = collections.Counter(ds).most_common(1)[0][0]
                        btype = {2: "upazila", 3: "district", 4: "division"}.get(cyc, "upazila_or_higher")
                    else:
                        btype = "upazila_or_higher"
            if hz_tree is not None and len(hz_tree.query(h.buffer(6))) >= 2:
                btype = "international"
            out["boundaries"].append((h, dict(btype=btype, layer="halo", basis="dash")))
        # short connector arcs cannot show a full dash cycle: inherit from touching arcs when they agree
        LINE_TYPES = {"upazila", "district", "division", "international"}
        def _ends(g):
            c = list(g.coords)
            return [(round(c[0][0]), round(c[0][1])), (round(c[-1][0]), round(c[-1][1]))]
        for _ in range(3):
            node = collections.defaultdict(list)
            for k, (g, a) in enumerate(out["boundaries"]):
                for e in _ends(g):
                    node[e].append(k)
            changed = False
            for k, (g, a) in enumerate(out["boundaries"]):
                if a["btype"] not in ("upazila_or_higher", "unknown"):
                    continue
                nb = {out["boundaries"][j][1]["btype"] for e in _ends(g) for j in node[e] if j != k}
                nb &= LINE_TYPES
                if len(nb) == 1:
                    a["btype"], a["basis"] = nb.pop(), "inherited"
                    changed = True
            if not changed:
                break
    else:  # fallback: stitch the black dashes (type from width only)
        for w_, items in bdash.items():
            for pts in stitch(items, BOUNDARY_LINK):
                if len(pts) >= 2:
                    bt = {1.44: "district", 1.2: "upazila_or_higher", 0.72: "union", 0.48: "municipal"}[w_]
                    out["boundaries"].append((LineString(pts), dict(btype=bt, layer="dashed", basis="width")))

    # ---- point symbols (glyph clusters)
    glyphs = []
    for t in texts:
        if not t["font"] or not t["font"].startswith("ESRI") or not G.inframe(t["x"], t["y"]):
            continue
        if t["font"] in ("ESRIHazardousMaterials", "ESRINorth"):
            continue
        hx = t["raw"][:1].hex() if t["raw"] else ""
        cx, cy = GLYPH_CENTER.get((t["font"], hx), DEFAULT_CENTER)
        glyphs.append((t["x"] + cx * t["size"], t["y"] + cy * t["size"], (t["font"], hx, _rgb2(t["fill"])), t["layer"]))
    glyphs.sort(key=lambda g: (round(g[0] / 3), round(g[1] / 3)))
    used = [False] * len(glyphs)
    gt = STRtree([Point(g[0], g[1]) for g in glyphs]) if glyphs else None
    for i, g in enumerate(glyphs):
        if used[i]:
            continue
        near = [j for j in gt.query(Point(g[0], g[1]).buffer(1.2)) if not used[j]]
        for j in near:
            used[j] = True
        sigs = {glyphs[j][2] for j in near}
        cls, note = classify_symbol(sigs)
        cx = sum(glyphs[j][0] for j in near) / len(near)
        cy = sum(glyphs[j][1] for j in near) / len(near)
        out["points"].append((Point(cx, cy), dict(fclass=cls, note=note, layer=glyphs[near[0]][3])))

    # ---- text labels, and names for HQ / market / growth-centre points
    labels = assemble_labels(G, texts)
    name_points(out["points"], labels)
    for l in labels:
        kind = "road_id" if re.fullmatch(r"\d{3,5}", l["text"]) else "place"
        out["labels"].append((Point(l["x"], l["y"]), dict(text=l["text"], size=round(l["size"], 1), angle=round(l["angle"]), kind=kind)))
    return G, out, texts, stats


def finish(G, out):
    """clip to frame, convert to WGS84.  Returns dict class -> list of (shapely geom WGS84, attrs)."""
    res = {}
    for cls, items in out.items():
        lst = []
        for g, a in items:
            if cls != "points":
                try:
                    g = g.intersection(G.frame_box)
                except Exception:
                    g = shapely.make_valid(g).intersection(G.frame_box)
                if g.is_empty:
                    continue
            elif not G.frame_box.contains(g):
                continue
            want = {"roads": "LineString", "boundaries": "LineString", "rivers": "LineString", "railways": "LineString",
                    "embankments": "LineString", "points": "Point", "labels": "Point"}.get(cls, "Polygon")
            for part in shapely.get_parts(g):
                if part.is_empty or part.geom_type != want or (want == "LineString" and part.length < 1e-9):
                    continue
                lst.append((G.to_wgs84(part), a))
        res[cls] = lst
    return res

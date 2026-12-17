"""
lged_vec.py - extract georeferenced vector geometry from LGED GeoPDF maps.

LGED maps are ArcMap exports (ISO 32000 GeoPDF).  Every path in the page content
stream is tagged with the ArcMap layer it came from (optional-content group), and
the map frame is tied to lat/long corners.  This module

  1. parses the page content stream into styled paths / text runs (page coords),
  2. reads the GeoPDF viewport + CRS and builds page -> projected (LCC) coordinates.

No curves are used by these maps (only m/l/h), so the parser is deliberately small.
"""
import re
import math
import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)

# ----------------------------------------------------------------------------
# Content-stream tokenizer / interpreter
# ----------------------------------------------------------------------------
_TOK = re.compile(
    rb"""
    (?P<ws>[\s\x00]+)
  | (?P<cm>%[^\r\n]*)
  | (?P<num>[+-]?(?:\d+\.?\d*|\.\d+))
  | (?P<name>/[^\s/\[\]()<>{}%]*)
  | (?P<str>\((?:\\.|[^\\()])*\))
  | (?P<dict><<|>>)
  | (?P<hex><[0-9A-Fa-f\s]*>)
  | (?P<arr>[\[\]])
  | (?P<op>[A-Za-z'"*]+)
    """,
    re.X | re.S,
)


def _unescape_pdf_string(b):
    out = bytearray()
    i = 0
    b = b[1:-1]
    while i < len(b):
        c = b[i]
        if c == 0x5C and i + 1 < len(b):  # backslash
            i += 1
            c = b[i]
            m = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
            if c in m:
                out.append(m[c])
            elif 0x30 <= c <= 0x37:
                j = i
                while j < len(b) and j < i + 3 and 0x30 <= b[j] <= 0x37:
                    j += 1
                out.append(int(b[i:j], 8) & 0xFF)
                i = j - 1
            elif c in (10, 13):
                pass
            else:
                out.append(c)
        else:
            out.append(c)
        i += 1
    return bytes(out)


def _mul(a, b):
    """Concatenate matrices: result = a x b  (PDF row-vector convention)."""
    return (
        a[0] * b[0] + a[1] * b[2],
        a[0] * b[1] + a[1] * b[3],
        a[2] * b[0] + a[3] * b[2],
        a[2] * b[1] + a[3] * b[3],
        a[4] * b[0] + a[5] * b[2] + b[4],
        a[4] * b[1] + a[5] * b[3] + b[5],
    )


def _apply(m, x, y):
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def _rgb(vals, n):
    if n == 1:
        return (vals[0],) * 3
    if n == 3:
        return tuple(vals)
    if n == 4:  # cmyk -> rgb (naive)
        c, m, y, k = vals
        return ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
    return None


def layer_names(doc, page):
    """Map '/OCn' property names used in the content stream -> ArcMap layer name."""
    names = {}
    kind, val = doc.xref_get_key(page.xref, "Resources")
    res_xref = None
    if kind == "xref":
        res_xref = int(val.split()[0])
    props = None
    if res_xref:
        k2, v2 = doc.xref_get_key(res_xref, "Properties")
        if k2 == "dict":
            props = v2
    else:
        k2, v2 = doc.xref_get_key(page.xref, "Resources/Properties")
        if k2 == "dict":
            props = v2
    if not props:
        return names
    ocgs = doc.get_ocgs()
    for m in re.finditer(r"/(\w+)\s+(\d+)\s+0\s+R", props):
        xr = int(m.group(2))
        nm = ocgs.get(xr, {}).get("name")
        if nm is None:
            kk, vv = doc.xref_get_key(xr, "Name")
            nm = vv
        names[m.group(1)] = nm.strip("\x00").strip()
    return names


def parse_page(doc, page):
    """Return (paths, texts).

    path: dict(layer, paint('S'|'F'|'B'), stroke, fill, width, dash, subpaths=[(pts, closed)])
    text: dict(layer, x, y, size, font, raw(bytes), fill)
    Coordinates are PDF user space (origin bottom-left) of the page.
    """
    lname = layer_names(doc, page)
    data = b"\n".join(doc.xref_stream(x) for x in page.get_contents())

    stack = []  # (ctm, stroke, fill, width, dash)
    ctm = (1, 0, 0, 1, 0, 0)
    stroke = (0, 0, 0)
    fill = (0, 0, 0)
    width = 1.0
    dash = ""
    layers = []  # layer stack, None entries for non-OC marked content

    paths, texts = [], []
    sub = []  # current subpath points (raw user coords)
    subs = []  # finished subpaths [(pts, closed)]
    cur = None

    # text state
    tm = (1, 0, 0, 1, 0, 0)
    tlm = tm
    font, fsize = None, 0.0
    in_text = False

    operands = []
    arr = None

    def cur_layer():
        for l in reversed(layers):
            if l:
                return l
        return ""

    def finish_sub(closed=False):
        nonlocal sub
        if len(sub) >= 1:
            subs.append((sub, closed))
        sub = []

    def emit(paint):
        nonlocal subs
        finish_sub(False)
        if subs:
            sp = [([_apply(ctm, x, y) for x, y in pts], cl) for pts, cl in subs]
            paths.append(
                dict(
                    layer=cur_layer(),
                    paint=paint,
                    stroke=stroke,
                    fill=fill,
                    width=width * math.sqrt(abs(ctm[0] * ctm[3] - ctm[1] * ctm[2])),
                    dash=dash,
                    subpaths=sp,
                )
            )
        subs = []

    for m in _TOK.finditer(data):
        kind = m.lastgroup
        if kind in ("ws", "cm", "dict"):
            continue
        tok = m.group()
        if kind == "num":
            v = float(tok)
            (arr if arr is not None else operands).append(v)
        elif kind == "name":
            (arr if arr is not None else operands).append(tok[1:].decode("latin1"))
        elif kind == "str":
            (arr if arr is not None else operands).append(_unescape_pdf_string(tok))
        elif kind == "hex":
            h = re.sub(rb"\s", b"", tok[1:-1])
            if len(h) % 2:
                h += b"0"
            (arr if arr is not None else operands).append(bytes.fromhex(h.decode()))
        elif kind == "arr":
            if tok == b"[":
                arr = []
            else:
                operands.append(arr)
                arr = None
        else:  # operator
            op = tok.decode("latin1")
            o = operands
            try:
                if op == "m":
                    finish_sub(False)
                    sub = [(o[-2], o[-1])]
                elif op == "l":
                    sub.append((o[-2], o[-1]))
                elif op == "re":
                    x, y, w, h = o[-4:]
                    finish_sub(False)
                    subs.append(([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)], True))
                elif op == "h":
                    if sub:
                        finish_sub(True)
                elif op in ("S",):
                    emit("S")
                elif op == "s":
                    finish_sub(True) if sub else None
                    emit("S")
                elif op in ("f", "F", "f*"):
                    emit("F")
                elif op in ("B", "B*", "b", "b*"):
                    emit("B")
                elif op == "n":
                    sub, subs = [], []
                elif op in ("W", "W*"):
                    pass
                elif op == "q":
                    stack.append((ctm, stroke, fill, width, dash))
                elif op == "Q":
                    if stack:
                        ctm, stroke, fill, width, dash = stack.pop()
                elif op == "cm":
                    ctm = _mul(tuple(o[-6:]), ctm)
                elif op == "w":
                    width = o[-1]
                elif op == "d":
                    dash = "%s %s" % (o[-2], o[-1]) if len(o) >= 2 else ""
                elif op in ("RG", "G", "K"):
                    n = {"RG": 3, "G": 1, "K": 4}[op]
                    stroke = _rgb(o[-n:], n)
                elif op in ("rg", "g", "k"):
                    n = {"rg": 3, "g": 1, "k": 4}[op]
                    fill = _rgb(o[-n:], n)
                elif op == "BDC":
                    if len(o) >= 2 and o[-2] == "OC":
                        layers.append(lname.get(o[-1], o[-1]))
                    else:
                        layers.append(None)
                elif op == "BMC":
                    layers.append(None)
                elif op == "EMC":
                    if layers:
                        layers.pop()
                elif op == "BT":
                    in_text = True
                    tm = tlm = (1, 0, 0, 1, 0, 0)
                elif op == "ET":
                    in_text = False
                elif op == "Tf":
                    font, fsize = o[-2], o[-1]
                elif op == "Tm":
                    tm = tlm = tuple(o[-6:])
                elif op in ("Td", "TD"):
                    tlm = _mul((1, 0, 0, 1, o[-2], o[-1]), tlm)
                    tm = tlm
                elif op in ("Tj", "'", '"'):
                    s = o[-1]
                    mm = _mul(tm, ctm)
                    x, y = _apply(mm, 0, 0)
                    texts.append(
                        dict(layer=cur_layer(), x=x, y=y, size=fsize * math.hypot(*mm[:2]), font=font, raw=s, fill=fill,
                             angle=math.degrees(math.atan2(mm[1], mm[0])))
                    )
                elif op == "TJ":
                    s = b"".join(e for e in o[-1] if isinstance(e, bytes))
                    mm = _mul(tm, ctm)
                    x, y = _apply(mm, 0, 0)
                    texts.append(
                        dict(layer=cur_layer(), x=x, y=y, size=fsize * math.hypot(*mm[:2]), font=font, raw=s, fill=fill,
                             angle=math.degrees(math.atan2(mm[1], mm[0])))
                    )
            except (IndexError, TypeError):
                pass
            operands = []
    return paths, texts


# ----------------------------------------------------------------------------
# GeoPDF georeferencing
# ----------------------------------------------------------------------------
def _wkt_num(wkt, key, default=None):
    m = re.search(r'PARAMETER\["%s",([-\d.eE]+)\]' % key, wkt, re.I)
    return float(m.group(1)) if m else default


def lcc_proj4(wkt):
    """Build a PROJ string for the LCC CRS described by an Esri WKT (ellipsoid kept as stated)."""
    sph = re.search(r'SPHEROID\["[^"]*",([\d.]+),([\d.]+)\]', wkt)
    a, invf = float(sph.group(1)), float(sph.group(2))
    return (
        "+proj=lcc +lat_1=%.10f +lat_2=%.10f +lat_0=%.10f +lon_0=%.10f +k_0=%.10f "
        "+x_0=%.4f +y_0=%.4f +a=%.4f +rf=%.6f +units=m +no_defs"
        % (
            _wkt_num(wkt, "Standard_Parallel_1"),
            _wkt_num(wkt, "Standard_Parallel_2"),
            _wkt_num(wkt, "Latitude_Of_Origin"),
            _wkt_num(wkt, "Central_Meridian"),
            _wkt_num(wkt, "Scale_Factor", 1.0),
            _wkt_num(wkt, "False_Easting"),
            _wkt_num(wkt, "False_Northing"),
            a,
            invf,
        )
    )


def read_georef(doc):
    """Return dict(bbox, gpts, lpts, wkt, proj4, datum) or None when the PDF is not a GeoPDF."""
    for x in range(1, doc.xref_length()):
        o = doc.xref_object(x, compressed=False) or ""
        if "/GPTS" in o and "/Measure" in o:
            gp = [float(v) for v in re.search(r"/GPTS\s*\[([^\]]+)\]", o).group(1).split()]
            lp = [float(v) for v in re.search(r"/LPTS\s*\[([^\]]+)\]", o).group(1).split()]
            gcs = re.search(r"/GCS (\d+) 0 R", o)
            wkt = None
            if gcs:
                w = doc.xref_object(int(gcs.group(1)), compressed=False)
                mm = re.search(r"/WKT \((.*)\)\s*(?:/|>>)", w, re.S)
                wkt = mm.group(1) if mm else None
            # viewport BBox (find the page dict referencing this measure)
            bbox = None
            for y in range(1, doc.xref_length()):
                oo = doc.xref_object(y, compressed=False) or ""
                if "/Viewport" in oo and ("/Measure %d 0 R" % x) in oo:
                    bb = re.search(r"/BBox\s*\[([^\]]+)\]", oo)
                    bbox = [float(v) for v in bb.group(1).split()]
                    break
            if bbox is None or wkt is None:
                return None
            datum = re.search(r'DATUM\["([^"]+)"', wkt)
            return dict(bbox=bbox, gpts=gp, lpts=lp, wkt=wkt, proj4=lcc_proj4(wkt), datum=datum.group(1) if datum else "?")
    return None


def build_transform(geo):
    """Page coords -> projected (LCC) coords.  Returns (func, frame_polygon_page, info).

    The LPTS unit-square point (u,v) sits at page (x1 + u*(x2-x1), y1 + v*(y2-y1)) where
    [x1 y1 x2 y2] is the viewport BBox in the order ArcMap wrote it.  Lat/long corners are
    projected to the stated LCC; the page frame must then be an axis-aligned, north-up
    rectangle in projected space, so a pure scale+translate suffices (checked, not assumed).
    """
    from pyproj import Transformer

    x1, y1, x2, y2 = geo["bbox"]
    lp = geo["lpts"]
    gp = geo["gpts"]
    t = Transformer.from_crs("+proj=longlat " + re.search(r"\+a=\S+ \+rf=\S+", geo["proj4"]).group(0) + " +no_defs", geo["proj4"], always_xy=True)
    pg, pr = [], []
    for i in range(0, len(lp), 2):
        u, v = lp[i], lp[i + 1]
        pg.append((x1 + u * (x2 - x1), y1 + v * (y2 - y1)))
        lat, lon = gp[i], gp[i + 1]
        pr.append(t.transform(lon, lat))
    # least-squares scale+translate (sx, sy, tx, ty) separately per axis
    def fit(src, dst):
        n = len(src)
        ms, md = sum(src) / n, sum(dst) / n
        den = sum((s - ms) ** 2 for s in src)
        k = sum((s - ms) * (d - md) for s, d in zip(src, dst)) / den
        return k, md - k * ms

    kx, bx = fit([p[0] for p in pg], [p[0] for p in pr])
    ky, by = fit([p[1] for p in pg], [p[1] for p in pr])
    resid = max(
        max(abs(kx * a[0] + bx - b[0]), abs(ky * a[1] + by - b[1])) for a, b in zip(pg, pr)
    )
    info = dict(scale_x=kx, scale_y=ky, resid_m=resid)

    def f(x, y):
        return kx * x + bx, ky * y + by

    xs = sorted([x1, x2])
    ys = sorted([y1, y2])
    frame = [(xs[0], ys[0]), (xs[1], ys[0]), (xs[1], ys[1]), (xs[0], ys[1])]
    return f, frame, info

"""Split an ArcMap GeoPDF into one PDF/SVG per optional-content layer, keeping the original
styling exactly (colours, widths, dashes, fonts, marker symbols).
MuPDF's SVG writer ignores layer visibility, so the page content stream is filtered here:
everything inside `/OC /OCn BDC ... EMC` blocks of unselected layers is dropped."""
import re, sys, pymupdf
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from lged_vec import _TOK

def oc_resources(doc, page):
    """'/OCn' resource name -> (ocg xref, layer name)"""
    kind, val = doc.xref_get_key(page.xref, "Resources")
    props = None
    if kind == "xref":
        k2, v2 = doc.xref_get_key(int(val.split()[0]), "Properties")
        props = v2 if k2 == "dict" else None
    else:
        k2, v2 = doc.xref_get_key(page.xref, "Resources/Properties"); props = v2 if k2 == "dict" else None
    ocgs = doc.get_ocgs(); out = {}
    for m in re.finditer(r"/(\w+)\s+(\d+)\s+0\s+R", props or ''):
        xr = int(m.group(2)); out[m.group(1)] = (xr, ocgs.get(xr, {}).get('name', '?').strip('\x00').strip())
    return out

def tokens(stream):
    pos = 0; n = len(stream)
    while pos < n:
        m = _TOK.match(stream, pos)
        if not m:            # unknown byte: pass through
            yield ('raw', stream[pos:pos+1]); pos += 1; continue
        yield (m.lastgroup, m.group(0)); pos = m.end()

PATH_PAINT = {'S','s','f','F','f*','B','B*','b','b*'}
TEXT_SHOW = {'Tj','TJ',"'",'"'}
OTHER_PAINT = {'Do','sh'}

def filter_stream(stream, target):
    """Keep every graphics-state operator; suppress painting unless the innermost optional-content
    layer of that operator is in `target` (use None in target for content outside any layer).
    Suppressed path paints become 'n' (end path, no paint) so clipping/state stay intact."""
    out = []; stack = []; operands = []
    def innermost():
        for oc in reversed(stack):
            if oc is not None: return oc
        return None
    for kind, tok in tokens(stream):
        if kind in ('ws', 'cm'):
            continue
        if kind != 'op':
            operands.append(tok); continue
        op = tok.decode('latin1')
        if op in ('BDC', 'BMC'):
            vals = operands
            stack.append(vals[1][1:].decode() if op == 'BDC' and len(vals) >= 2 and vals[0] == b'/OC' else None)
        elif op == 'EMC':
            if stack: stack.pop()
        if op in PATH_PAINT and innermost() not in target:
            out.append(b'n'); operands = []; continue
        if (op in TEXT_SHOW or op in OTHER_PAINT) and innermost() not in target:
            operands = []; continue
        out += operands + [tok]; operands = []
    return b'\n'.join(out)

def _join(parts):
    b = bytearray()
    for p in parts:
        if b and not b[-1:].isspace() and not p[:1].isspace(): b += b' '
        b += p
    return bytes(b)

def layer_doc(src, target):
    d = pymupdf.open(src); page = d[0]
    xrefs = page.get_contents()
    stream = b''.join(d.xref_stream(x) for x in xrefs)
    new = filter_stream(stream, target)
    d.update_stream(xrefs[0], new)
    for x in xrefs[1:]: d.update_stream(x, b'')
    return d

if __name__ == '__main__':
    src = sys.argv[1]
    d = pymupdf.open(src); page = d[0]
    res = oc_resources(d, page)
    stream = b''.join(d.xref_stream(x) for x in page.get_contents())
    # nesting / usage survey
    depth = 0; stack = []; counts = {}; nested = set(); operands = []
    for kind, tok in tokens(stream):
        if kind == 'op':
            op = tok.decode('latin1')
            if op == 'BDC':
                vals = [t for t in operands if not t.isspace()]
                if vals and vals[0] == b'/OC':
                    nm = vals[1][1:].decode()
                    if any(s for s in stack): nested.add(nm)
                    stack.append(nm); counts[nm] = counts.get(nm, 0) + 1
                else: stack.append(None)
            elif op == 'BMC': stack.append(None)
            elif op == 'EMC' and stack: stack.pop()
            operands = []
        elif kind not in ('ws','cm'): operands.append(tok)
    for k in sorted(res, key=lambda s: int(re.sub(r'\D','',s) or 0)):
        print(k, res[k], 'blocks', counts.get(k, 0), 'NESTED' if k in nested else '')

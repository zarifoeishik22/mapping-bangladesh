"""Make MapLibre glyph files (signed-distance-field PBF) from a font, so map labels can use it.

    python build_glyphs.py font.woff2 "Stack Name" OUTDIR
Writes OUTDIR/Stack Name/{0-255,256-511,8192-8447}.pbf.  Needs pillow, scipy, fonttools, brotli.
"""
import sys, io, os, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt
from fontTools.ttLib import TTFont

SIZE, BUF, RADIUS, CUTOFF, SS, ASCENDER = 24, 3, 8.0, 0.25, 8, 26   # ASCENDER as the usual glyph servers use


def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7f; n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n: return bytes(out)


def field(num, value):
    if isinstance(value, int): return varint(num << 3) + varint(value)
    return varint((num << 3) | 2) + varint(len(value)) + value


zig = lambda n: (n << 1) ^ (n >> 31)


def glyph(font, cp):
    ch = chr(cp)
    x0, y0, x1, y1 = font.getbbox(ch, anchor='ls')
    adv = int(round(font.getlength(ch) / SS))
    left, top = math.floor(x0 / SS), math.ceil(-y0 / SS)
    w, h = (math.ceil(x1 / SS) - left, top + math.ceil(y1 / SS)) if x1 > x0 else (0, 0)
    msg = field(1, cp)
    if w > 0 and h > 0:
        W, H = w + 2 * BUF, h + 2 * BUF
        im = Image.new('L', (W * SS, H * SS), 0)
        ImageDraw.Draw(im).text(((BUF - left) * SS, (BUF + top) * SS), ch, font=font, fill=255, anchor='ls')
        a = np.asarray(im) > 127
        d = (distance_transform_edt(~a) - distance_transform_edt(a)) / SS   # >0 outside
        d = d[SS // 2::SS, SS // 2::SS]
        sdf = np.clip(np.round(255 - 255 * (d / RADIUS + CUTOFF)), 0, 255).astype(np.uint8)
        msg += field(2, sdf.tobytes())
    return msg + field(3, max(w, 0)) + field(4, max(h, 0)) + field(5, zig(left)) + field(6, zig(top - ASCENDER)) + field(7, adv)


def main(path, stack, outdir):
    tt = TTFont(path); tt.flavor = None
    buf = io.BytesIO(); tt.save(buf)
    cmap = tt.getBestCmap()
    font = ImageFont.truetype(io.BytesIO(buf.getvalue()), SIZE * SS, layout_engine=ImageFont.Layout.BASIC)
    os.makedirs(os.path.join(outdir, stack), exist_ok=True)
    for lo in (0, 256, 8192):
        rng = '%d-%d' % (lo, lo + 255)
        glyphs = b''.join(field(3, glyph(font, cp)) for cp in range(lo, lo + 256) if cp in cmap)
        open(os.path.join(outdir, stack, rng + '.pbf'), 'wb').write(field(1, field(1, stack.encode()) + field(2, rng.encode()) + glyphs))


if __name__ == '__main__':
    main(*sys.argv[1:4])

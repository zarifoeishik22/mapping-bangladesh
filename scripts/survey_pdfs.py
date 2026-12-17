"""Survey every LGED PDF: GeoPDF metadata, CRS, OCG layer names, page size."""
import sys, json, re, glob, os, multiprocessing as mp
import pymupdf
pymupdf.TOOLS.mupdf_display_errors(False)
ROOT = sys.argv[1]

def survey(path):
    rel = os.path.relpath(path, ROOT)
    out = {"file": rel, "ok": False}
    try:
        d = pymupdf.open(path)
        p = d[0]
        out["pages"] = len(d)
        out["creator"] = d.metadata.get("creator")
        out["size"] = [round(p.rect.width), round(p.rect.height)]
        vp = None
        for x in range(1, d.xref_length()):
            o = d.xref_object(x, compressed=False) or ""
            if "/GPTS" in o:
                vp = x; break
        out["geopdf"] = vp is not None
        if vp:
            o = d.xref_object(vp, compressed=False)
            out["gpts"] = [float(v) for v in re.search(r"/GPTS\s*\[([^\]]+)\]", o).group(1).split()]
            m = re.search(r"/GCS (\d+) 0 R", o)
            if m:
                w = d.xref_object(int(m.group(1)), compressed=False)
                mm = re.search(r"/WKT \((.*)\)\s*>>", w, re.S)
                out["wkt"] = mm.group(1) if mm else w[:200]
            else:
                out["wkt"] = "inline"
        out["layers"] = sorted({v["name"].strip("\x00") for v in d.get_ocgs().values()})
        out["ok"] = True
    except Exception as e:
        out["err"] = str(e)[:200]
    return out

if __name__ == "__main__":
    files = sorted(glob.glob(os.path.join(ROOT, "**/*.pdf"), recursive=True))
    with mp.Pool(os.cpu_count()) as pool:
        res = pool.map(survey, files, chunksize=8)
    json.dump(res, open(sys.argv[2], "w"))
    print(len(res), "surveyed")

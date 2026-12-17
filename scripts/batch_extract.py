"""Run extract_map over every GeoPDF; write one pickle per class + qa table.
usage: batch_extract.py <pdf_root> <out_dir> [limit]"""
import sys, os, glob, re, json, pickle, collections, time, traceback
import multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pymupdf, shapely
import extract_map as E, lged_vec as L

ROOT = sys.argv[1]; OUT = sys.argv[2]
def work(rel):
    parts = rel.split("/")
    stem = os.path.splitext(parts[-1])[0]
    meta = dict(division=parts[0], district=parts[1] if len(parts) > 3 else "", upazila=parts[2] if len(parts) > 3 else "",
                src=rel, map_type="road" if stem.lower().endswith("_road") else "general")
    t = time.time()
    try:
        doc = pymupdf.open(os.path.join(ROOT, rel))
        G, out, texts, stats = E.extract(doc)
        res = E.finish(G, out)
        scale = abs(G.info["scale_x"]) * 72 / 0.0254  # metres per pt -> 1:N
        meta.update(datum_label=G.geo["datum"], resid_m=round(G.info["resid_m"], 2), scale_1_to=round(scale),
                    ok=True)
        rows = {c: [(shapely.to_wkb(g), a) for g, a in v] for c, v in res.items()}
        meta["counts"] = {c: len(v) for c, v in rows.items()}
        meta["unclassified"] = dict(stats.most_common(12))
        meta["secs"] = round(time.time() - t, 2)
        return meta, rows
    except Exception as e:
        meta.update(ok=False, err=repr(e)[:300], tb=traceback.format_exc()[-400:])
        return meta, {}

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    survey = {x["file"]: x for x in json.load(open(os.path.join(os.path.dirname(OUT.rstrip('/')), "survey.json")))}
    files = sorted(f for f, s in survey.items() if s.get("geopdf"))
    if len(sys.argv) > 3: files = files[:: max(1, len(files) // int(sys.argv[3]))][: int(sys.argv[3])]
    t0 = time.time()
    with mp.Pool(4) as pool:
        results = pool.map(work, files, chunksize=4)
    metas = [m for m, _ in results]
    json.dump(metas, open(os.path.join(OUT, "qa.json"), "w"))
    byclass = collections.defaultdict(list)
    for m, rows in results:
        for c, v in rows.items():
            for wkb, a in v:
                byclass[c].append((wkb, dict(a, **{k: m[k] for k in ("division", "district", "upazila", "src", "map_type")})))
    for c, v in byclass.items():
        pickle.dump(v, open(os.path.join(OUT, c + ".pkl"), "wb"))
    print("maps ok: %d / %d  | failed: %d | %.0fs" % (sum(m["ok"] for m in metas), len(metas), sum(not m["ok"] for m in metas), time.time() - t0))
    print({c: len(v) for c, v in byclass.items()})

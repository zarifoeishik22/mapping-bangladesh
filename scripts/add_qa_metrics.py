"""usage: add_qa_metrics.py <qa_maps.csv> <reference_check.csv> <neighbour_check.csv>"""
import sys, pandas as pd
qa, ref, nb = sys.argv[1:4]
q = pd.read_csv(qa)
q["key"] = q["src"].str.replace(".pdf", "", regex=False)
r = pd.read_csv(ref)[["src", "median_m"]].rename(columns={"src": "key", "median_m": "offset_vs_reference_m"})
n = pd.read_csv(nb)[["src", "median_gap_m"]].rename(columns={"src": "key", "median_gap_m": "neighbour_border_gap_m"})
q = q.drop(columns=[c for c in ("offset_vs_reference_m", "neighbour_border_gap_m") if c in q]).merge(r, on="key", how="left").merge(n, on="key", how="left").drop(columns="key")
q["offset_vs_reference_m"] = q["offset_vs_reference_m"].round(0)
q["neighbour_border_gap_m"] = q["neighbour_border_gap_m"].round(1)
def flags(row):
    fl = [] if pd.isna(row["flags"]) else [x for x in str(row["flags"]).split("; ") if x]
    fl = [x for x in fl if not x.startswith("boundary differs")]
    if row["role"] == "base" and row["offset_vs_reference_m"] > 400:
        fl.append("boundary differs >400 m from open reference (see docs/METHOD.md)")
    return "; ".join(fl)
q["flags"] = q.apply(flags, axis=1)
q.to_csv(qa, index=False)
b = q[q["role"] == "base"]
print("base maps:", len(b), "| flagged:", int((b["flags"] != "").sum()))
print(b["flags"][b["flags"] != ""].str.split("; ").explode().value_counts().to_string())

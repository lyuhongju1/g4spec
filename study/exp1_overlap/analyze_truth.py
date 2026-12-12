"""Exp 1d analysis: g4spec and Geant4 against analytic truth, by overlap depth. Usage: analyze_truth.py curved.jsonl g4_a.jsonl [g4_b.jsonl ...]"""
import collections, json, sys
import numpy as np
muts = [json.loads(l) for l in open(sys.argv[1])]
def score(pred):
    c = collections.Counter()
    for m in muts:
        p = pred(m)
        if p is None: c["error"] += 1; continue
        c[("TP" if p else "FN") if m["truth"] else ("FP" if p else "TN")] += 1
    return c
bins = [(1e-3, 1e-2), (1e-2, 1e-1), (1e-1, 1.0)]
def by_depth(pred):
    out = []
    for lo, hi in bins:
        pos = [m for m in muts if m["truth"] and lo <= m["mutation"]["eps_mm"] < hi]
        out.append(f"[{lo:g},{hi:g}) mm: {sum(bool(pred(m)) for m in pos)}/{len(pos)}")
    return "  ".join(out)
methods = {"g4spec validate": lambda m: m["g4spec_geom"]}
for path in sys.argv[2:]:
    g = {json.loads(l)["id"]: json.loads(l) for l in open(path)}
    methods[f"Geant4 CheckOverlaps res={next(iter(g.values()))['res']}"] = (lambda g: lambda m: g[m["id"]]["g4"].get("g4_overlap") if m["id"] in g else None)(g)
for name, pred in methods.items():
    c = score(pred); print(f"{name}: {dict(c)}")
    print(f"   detected overlaps by depth: {by_depth(pred)}")
    per = collections.defaultdict(collections.Counter)
    for m in muts:
        p = pred(m)
        if p is None: continue
        per[m["base"]][("TP" if p else "FN") if m["truth"] else ("FP" if p else "TN")] += 1
    print("   " + "; ".join(f"{k} {dict(v)}" for k, v in per.items()))

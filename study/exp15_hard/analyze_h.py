"""Exp 15 analysis, as registered in PREREGISTRATION_H.md. Usage: analyze_h.py <main runs dir>
Needs graded_h.json (grade_h.py) beside the runs dir and geomcheck.json (check_geom_h.py) inside it."""
import collections, itertools, json, pathlib, sys
import numpy as np
from scipy import stats
d = pathlib.Path(sys.argv[1])
G = {r["run"]: r for r in json.load(open(d.parent / "graded_h.json")) if pathlib.Path(d / r["run"]).exists()}
C = {r["run"]: r for r in json.load(open(d / "geomcheck.json"))}
rows = []
for k, g in G.items():
    c = C.get(k, {}); rows.append({**g, "last_error": bool(c.get("last_error")), "any_error": bool(c.get("any_error")),
                                   "n_captures": c.get("n_captures", 0), "correct": g["verdict"] == "correct"})
ARMS = ["raw", "raw_guide2", "g4spec", "g4spec_nocheck"]
def rate(rs, f): return sum(r[f] for r in rs), len(rs)
print("runs", len(rows))
for a in ARMS:
    rs = [r for r in rows if r["arm"] == a]
    print(f"{a:15s} correct {rate(rs, 'correct')}  silent error (last geometry) {rate(rs, 'last_error')}  any {rate(rs, 'any_error')}"
          f"  no capture {sum(r['n_captures'] == 0 for r in rs)}  cost ${sum(r['cost'] for r in rs):.2f}  median turns {np.median([r['turns'] for r in rs]) if rs else '-'}")
tests = []
for f, (a, b) in itertools.product(["last_error", "correct"], [("g4spec", "g4spec_nocheck"), ("g4spec", "raw_guide2")]):
    x, nx = rate([r for r in rows if r["arm"] == a], f); y, ny = rate([r for r in rows if r["arm"] == b], f)
    p = stats.fisher_exact([[x, nx - x], [y, ny - y]])[1] if nx and ny else float("nan")
    per = collections.defaultdict(lambda: [[], []])
    for r in rows:
        if r["arm"] in (a, b): per[r["task"]][0 if r["arm"] == a else 1].append(r[f])
    diffs = [np.mean(u) - np.mean(v) for u, v in per.values() if u and v]
    w = stats.wilcoxon(diffs).pvalue if sum(1 for q in diffs if q) > 0 else 1.0
    tests.append((f, a, b, x, nx, y, ny, p, w, sum(q > 0 for q in diffs), sum(q < 0 for q in diffs), sum(q == 0 for q in diffs)))
ps = sorted(range(len(tests)), key=lambda i: tests[i][7]); holm = [None] * len(tests); run = 0
for rank, i in enumerate(ps):
    run = max(run, min(1.0, (len(tests) - rank) * tests[i][7])); holm[i] = run
for t, h in zip(tests, holm):
    print(f"{t[0]:10s} {t[1]} {t[3]}/{t[4]} vs {t[2]} {t[5]}/{t[6]}: Fisher p {t[7]:.3g}, Holm {h:.3g}; tasks ahead/behind/tied {t[9]}/{t[10]}/{t[11]}, Wilcoxon p {t[8]:.3g}")
for e in (True, False):
    rs = [r for r in rows if r["last_error"] == e]
    print(f"correct among runs {'with' if e else 'without'} a silent error: {rate(rs, 'correct')}")
for m in sorted({r["model"] for r in rows}):
    for a in ARMS:
        rs = [r for r in rows if r["model"] == m and r["arm"] == a]
        print(f"  {m:22s} {a:15s} correct {rate(rs, 'correct')} silent {rate(rs, 'last_error')}")
for t in sorted({r["task"] for r in rows}):
    print(f"  {t:22s} " + "  ".join(f"{a}: {rate([r for r in rows if r['task'] == t and r['arm'] == a], 'correct')}/{rate([r for r in rows if r['task'] == t and r['arm'] == a], 'last_error')[0]}e" for a in ARMS))
print("total cost $%.2f" % sum(r["cost"] for r in rows))

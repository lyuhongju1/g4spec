"""Analysis of the exploratory control (PLAN.md). Usage: analyze_ctrl.py <results.jsonl>"""
import json, math, sys
rows = {}
for l in open(sys.argv[1]):
    r = json.loads(l)
    if r["state"] == "completed":
        x = r["edep_total_MeV"]; n = len(x); m = sum(x) / n
        sd = math.sqrt(sum((v - m) ** 2 for v in x) / (n - 1)); rows[r["arm"]] = (m, sd / math.sqrt(n), n)
c, ce, _ = rows["correct"]
print(f"correct: {c:.3f} +- {ce:.3f} MeV")
rel = {}
for arm, (m, e, n) in rows.items():
    if arm == "correct": continue
    s = (m - c) / c * 100; se = math.hypot(e / c, m * ce / c ** 2) * 100; rel[arm] = (m, e)
    print(f"{arm:16s} mean {m:.3f} +- {e:.3f}  shift {s:+.2f} +- {se:.2f} %  z {(m - c) / math.hypot(e, ce):+.1f}")
for d in ("d10", "d100"):
    if f"{d}_overlap" not in rel: continue
    mo, eo = rel[f"{d}_overlap"]
    for ctl in ("leadwins", "scintwins"):
        if f"{d}_{ctl}" in rel:
            mc, ec = rel[f"{d}_{ctl}"]
            print(f"{d}: overlap - {ctl}: {(mo - mc) / c * 100:+.2f} % of correct, z {(mo - mc) / math.hypot(eo, ec):+.1f}")

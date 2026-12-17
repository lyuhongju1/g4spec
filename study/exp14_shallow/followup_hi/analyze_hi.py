"""Analysis for the exploratory follow-up (PLAN.md). Usage: analyze_hi.py <out dir>."""
import json, math, pathlib, sys
recs = {json.loads(l)["arm"]: json.loads(l) for l in (pathlib.Path(sys.argv[1]) / "results.jsonl").read_text().splitlines() if l.strip()}
def ms(x):
    n = len(x); m = sum(x) / n; v = sum((a - m) ** 2 for a in x) / (n - 1); return m, math.sqrt(v / n), n
m0, s0, n0 = ms(recs["correct"]["edep_total_MeV"])
print(f"correct mean {m0:.4f} +- {s0:.4f} MeV (n {n0})")
for arm in ("null", "d1um", "d10um", "d100um"):
    if arm not in recs or "edep_total_MeV" not in recs[arm]: print(arm, "missing"); continue
    m, s, n = ms(recs[arm]["edep_total_MeV"])
    d = 100 * (m - m0) / m0; se = 100 * math.sqrt(s ** 2 + s0 ** 2) / m0
    print(f"{arm:7s} mean {m:.4f} shift {d:+.3f}% +- {se:.3f}% z {d / se:+.2f} (n {n})")

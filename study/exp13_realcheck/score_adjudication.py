"""Exp 13: score each run against the adjudicated set. A disputed finding is confirmed when Geant4 at 1,000,000
points reports it; undisputed findings (reported by all four runs) count as confirmed.
Usage: score_adjudication.py <out.json>"""
import json, pathlib, sys
OUTFILE = sys.argv[1]
sys.argv = [sys.argv[0], "out", "unused"]
src = pathlib.Path("compare.py").read_text(encoding="utf-8").split("summary = {}")[0]
ns = {"__name__": "lib"}; exec(src, ns)
res = {}
for s in ("g4_G01_matricesandloops", "sbnd_sbnd_v02_06_nowires", "lariat_lariat", "microboone_microboonev12_nowires", "moller_mollerMother", "ldmx_det_v15"):
    dflt = json.loads(pathlib.Path("out", f"g4spec_{s}.json").read_text(encoding="utf-8")); cov = dflt["coverage"]
    runs = {"g4spec": ns["parse_g4spec"](dflt)[0],
            "g4spec_nolimits": ns["parse_g4spec"](json.loads(pathlib.Path("out_nolimits", f"g4spec_{s}.json").read_text(encoding="utf-8")))[0]}
    for r in (1000, 10000):
        runs[f"g4_{r}"] = {k: d for k, d in ns["parse_g4"](pathlib.Path("out", f"g4_{r}_{s}.log")).items() if ns["in_scope"](k, cov)}
    allk = set().union(*runs.values()); disputed = {k for k in allk if not all(k in r for r in runs.values())}
    adj = pathlib.Path("adjudicate", f"{s}.log")
    g6 = ns["parse_g4"](adj) if adj.exists() else {}
    confirmed = (allk - disputed) | {k for k in disputed if k in g6}
    unconfirmed = disputed - confirmed
    row = {"findings_any_run": len(allk), "disputed": len(disputed), "confirmed": len(confirmed),
           "unconfirmed": len(unconfirmed), "new_at_1e6_not_in_any_run": len(set(k for k in g6 if ns["in_scope"](k, cov)) - allk)}
    for name, f in runs.items():
        row[name] = {"reported": len(f), "confirmed": len(set(f) & confirmed), "missed": len(confirmed - set(f)),
                     "unconfirmed": len(set(f) - confirmed)}
    row["unconfirmed_examples"] = [[k[0], k[1], sorted(k[2]) if isinstance(k[2], frozenset) else k[2],
                                    {n: f.get(k) for n, f in runs.items() if k in f}] for k in list(unconfirmed)[:8]]
    row["missed_by_g4_10000_depths"] = ns["bins"]([max(f.get(k) or 0 for f in runs.values()) for k in confirmed - set(runs["g4_10000"])])
    row["missed_by_g4spec_depths"] = ns["bins"]([max(f.get(k) or 0 for f in runs.values()) for k in confirmed - set(runs["g4spec"])])
    res[s] = row
json.dump(res, open(OUTFILE, "w"), indent=1, default=list)
for s, r in res.items():
    print("==", s, {k: r[k] for k in ("findings_any_run", "disputed", "confirmed", "unconfirmed", "new_at_1e6_not_in_any_run")})
    for n in ("g4spec", "g4spec_nolimits", "g4_1000", "g4_10000"):
        print(f"   {n:16s} {r[n]}")
    print("   missed by G4 10000, depth:", r["missed_by_g4_10000_depths"], "| missed by g4spec:", r["missed_by_g4spec_depths"])
    for e in r["unconfirmed_examples"][:4]: print("   unconfirmed:", e)

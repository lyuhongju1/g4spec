"""Exp 14 analysis, as registered in PREREGISTRATION_S.md. Usage: analyze_s.py <results.jsonl>"""
import json, sys
import numpy as np
R = {}
for l in open(sys.argv[1]):
    r = json.loads(l); R[(r["case"], r["arm"])] = r
Z = 3.2
def st(x):
    x = np.asarray(x, float); med = np.median(x)
    return x.mean(), x.std(ddof=1) / np.sqrt(len(x)), ((np.percentile(x, 84) - np.percentile(x, 16)) / 2 / med) if med > 0 else float("nan")
cases = sorted({c for c, _ in R})
out = []
for c in cases:
    cr = R[(c, "correct")]; keys = list(cr["edep"])
    nav_base = {(R[(c, a)]["g4_warnings"], R[(c, a)]["g4_errors"], R[(c, a)]["stuck"]) for a in ("correct", "null")}
    for a in ("null", "d1um", "d10um", "d100um"):
        m = R[(c, a)]
        for k in keys:
            mc, sc, rc = st(cr["edep"][k]); mm_, sm, rm = st(m["edep"][k])
            shift = 100 * (mm_ / mc - 1) if mc else float("nan"); se = 100 * np.hypot(sc, sm) / mc if mc else float("nan")
            z = (mm_ - mc) / np.hypot(sc, sm) if np.hypot(sc, sm) > 0 else 0.0
            row = {"case": c, "arm": a, "obs": k, "shift_pct": round(shift, 3), "se_pct": round(se, 3), "z": round(z, 2),
                   "measurable": bool(abs(z) >= Z), "res_correct": round(rc, 4), "res_mistake": round(rm, 4)}
            if c == "A3_nai":
                row["photopeak_correct"] = float((np.asarray(cr["edep"][k]) > 0.6607).mean())
                row["photopeak_mistake"] = float((np.asarray(m["edep"][k]) > 0.6607).mean())
            row["nav_problem"] = bool(m["state"] != "completed" or any(m[f] > max(b[i] for b in nav_base) for i, f in enumerate(("g4_warnings", "g4_errors", "stuck"))))
            out.append(row)
            print(f"{c:18s} {a:7s} {k:18s} shift {shift:+8.3f}% +- {se:6.3f}  z {z:+6.2f} {'MEASURABLE' if abs(z) >= Z else ''}"
                  f" res {rc:.3f}->{rm:.3f} nav_problem={row['nav_problem']}"
                  + (f" photopeak {row['photopeak_correct']:.4f}->{row['photopeak_mistake']:.4f}" if c == "A3_nai" else ""))
json.dump(out, open("analysis_s.json", "w"), indent=1)
prim = [r for r in out if r["obs"] == "edep_total_MeV" and r["arm"] != "null"]
print("measurable shifts (primary, total edep):", [(r["case"], r["arm"], r["shift_pct"]) for r in prim if r["measurable"]])
print("null arms measurable:", [(r["case"], r["shift_pct"]) for r in out if r["arm"] == "null" and r["measurable"]])
print("navigation problems:", [(r["case"], r["arm"]) for r in out if r["nav_problem"]])

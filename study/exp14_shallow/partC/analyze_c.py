"""Exp 14 Part C analysis, mirroring ../analyze_s.py (PREREGISTRATION_S.md). Usage: analyze_c.py <runs dir> <out.json>

Per case: shift of the mean energy deposit, published (overlapping) geometry vs corrected, in percent with its
standard error, and Welch z; the null arm (corrected geometry, other seed) vs corrected as the noise check. Measurable
at |z| >= 3.2 (the Parts A/B threshold). Geant4 messages are counted from each run's log as in run_shallow.py, over the
whole log and separately after the start of the event loop (@@BEAMON); a navigation problem is a count in the published
run above both the corrected and null runs, or a run that did not complete.
"""
import json, pathlib, re, sys
import numpy as np

runs, outp = pathlib.Path(sys.argv[1]), sys.argv[2]
Z = 3.2


def log_counts(t):
    return {"g4_warnings": len(re.findall(r"WWWW -* G4Exception-START", t)),
            "g4_errors": len(re.findall(r"EEEE -* G4Exception-START", t)),
            "stuck": len(re.findall(r"[Ss]tuck", t)),
            "exception_codes": sorted(set(re.findall(r"G4Exception\s*:\s*(\S+)", t)))[:20]}


def st(x):
    x = np.asarray(x, float); med = np.median(x)
    return x.mean(), x.std(ddof=1) / np.sqrt(len(x)), ((np.percentile(x, 84) - np.percentile(x, 16)) / 2 / med) if med > 0 else float("nan")


R = {}
for case in ("lariat", "moller"):
    for arm in ("correct", "null", "published"):
        j, lg = runs / f"{case}_{arm}.json", runs / f"{case}_{arm}.log"
        if not j.exists():
            continue
        r = json.load(open(j)); t = lg.read_text(errors="replace")
        r["state"] = "completed" if "@@DONE" in t and r["n"] == r["events_requested"] else "incomplete"
        r["log_all"] = log_counts(t)
        r["log_events"] = log_counts(t.split("@@BEAMON", 1)[1] if "@@BEAMON" in t else "")
        R[(case, arm)] = r

out = {"runs": [], "comparisons": []}
for (case, arm), r in R.items():
    out["runs"].append({"case": case, "arm": arm, "seed": r["seed"], "n": r["n"], "state": r["state"], "cpu_s": r["cpu_s"],
                        "wall_s": r["wall_s"], "log_all": r["log_all"], "log_events": r["log_events"],
                        "frac_nonzero_total": float((np.asarray(r["edep"]["edep_total_MeV"]) > 0).mean())})
    print(f"{case:7s} {arm:9s} seed {r['seed']} n {r['n']} {r['state']} cpu {r['cpu_s']:.0f} s  all-log {r['log_all']}  "
          f"event-loop {r['log_events']}")
for case in ("lariat", "moller"):
    if (case, "correct") not in R:
        continue
    cr = R[(case, "correct")]
    base = [R[(case, a)] for a in ("correct", "null") if (case, a) in R]
    for arm in ("null", "published"):
        if (case, arm) not in R:
            continue
        m = R[(case, arm)]
        for k in cr["edep"]:
            mc, sc, rc = st(cr["edep"][k]); mm_, sm, rm = st(m["edep"][k])
            se_abs = np.hypot(sc, sm)
            shift = 100 * (mm_ / mc - 1) if mc else float("nan"); se = 100 * se_abs / mc if mc else float("nan")
            z = (mm_ - mc) / se_abs if se_abs > 0 else 0.0
            nav = bool(m["state"] != "completed" or any(
                m[lk][f] > max(b[lk][f] for b in base) for lk in ("log_all", "log_events") for f in ("g4_warnings", "g4_errors", "stuck")))
            row = {"case": case, "arm": arm, "obs": k, "mean_correct": mc, "mean_arm": mm_, "shift_pct": round(shift, 3),
                   "se_pct": round(se, 3), "z": round(z, 2), "measurable": bool(abs(z) >= Z),
                   "res_correct": round(rc, 4), "res_arm": round(rm, 4),
                   "frac_nonzero_correct": float((np.asarray(cr["edep"][k]) > 0).mean()),
                   "frac_nonzero_arm": float((np.asarray(m["edep"][k]) > 0).mean()), "nav_problem": nav}
            out["comparisons"].append(row)
            print(f"{case:7s} {arm:9s} {k:30s} mean {mc:10.4f} -> {mm_:10.4f} MeV  shift {shift:+8.3f}% +- {se:6.3f}  "
                  f"z {z:+6.2f} {'MEASURABLE' if abs(z) >= Z else ''} nonzero {row['frac_nonzero_correct']:.4f}->"
                  f"{row['frac_nonzero_arm']:.4f} res {rc:.3f}->{rm:.3f} nav_problem={nav}")
json.dump(out, open(outp, "w"), indent=1)
prim = [r for r in out["comparisons"] if r["obs"] == "edep_total_MeV"]
print("measurable (primary):", [(r["case"], r["arm"], r["shift_pct"]) for r in prim if r["measurable"]])
print("navigation problems:", sorted({(r["case"], r["arm"]) for r in out["comparisons"] if r["nav_problem"]}))

"""Exp 4: what the mistakes g4spec blocks do to results when run anyway (as plain Geant4 would).
Each case: correct spec vs one mistake; Geant4's own overlap check is off (plain Geant4 default).
Usage: run_silent.py <repo> <out_dir>"""
import copy, json, os, pathlib, re, sys
repo, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
os.environ["G4SPEC_RUNS_DIR"] = str(out / "runs")
sys.path.insert(0, str(repo / "src"))
from g4spec import runner, cli
from g4spec.spec import parse_text
from g4spec.validate import validate
import numpy as np, pyarrow.parquet as pq

def ex(name): return parse_text(cli.example_text(name))
cases = []
# A: README example, scintillator shifted 1 mm into the lead
good = ex("sampling_calorimeter"); good["run"] = {"events": 2000, "seed": 21}
bad = copy.deepcopy(good); bad["volumes"][1]["position"] = [0, 0, "3 mm"]
cases.append(("A_scint_into_lead", good, bad))
# B: NaI crystal as a sibling of its can instead of a daughter
good = ex("shielded_scintillator"); good["run"] = {"events": 20000, "seed": 22}
bad = copy.deepcopy(good); cr = bad["volumes"][2]; cr.pop("parent"); cr["position"] = [0, 0, "6 cm"]
cases.append(("B_crystal_sibling_of_can", good, bad))
# C: silicon sensor as a sibling of its module envelope (same world position)
good = ex("silicon_telescope"); good["run"] = {"events": 3000, "seed": 23}
bad = copy.deepcopy(good); se = bad["volumes"][1]; se.pop("parent"); se["position"] = [0, 0, "-125.15 mm"]
se["repeat"] = {"count": 6, "pitch": "5 cm", "axis": "z", "anchor": "first"}
cases.append(("C_sensor_sibling_of_envelope", good, bad))
# D: crystal pitch 2.15 cm for 2.2 cm crystals (0.5 mm overlaps)
good = ex("crystal_calorimeter"); good["run"] = {"events": 300, "seed": 24}
bad = copy.deepcopy(good); bad["volumes"][0]["repeat"]["pitch"] = ["2.15 cm", "2.15 cm", 0]
cases.append(("D_pitch_below_size", good, bad))

def warnings_in(run_dir):
    text = (pathlib.Path(run_dir) / "g4.log").read_text(errors="replace")
    return {"g4exception_warnings": len(re.findall(r"WWWW -* G4Exception-START", text)),
            "g4exception_errors": len(re.findall(r"EEEE -* G4Exception-START", text)),
            "stuck_track_msgs": len(re.findall(r"[Ss]tuck", text))}

res = {}
for tag, good, bad in cases:
    rep = validate(bad)
    row = {"validation_errors": sorted({(i.code) for i in rep.errors}),
           "validation_first": next((f"[{i.code}] {i.message} | hint: {i.hint}" for i in rep.errors), None)}
    for label, spec, allow in (("correct", good, False), ("mistake", bad, True)):
        r = runner.run(spec, allow_overlaps=allow, native_overlap_check=False)
        assert r["state"] == "completed", (tag, label, r)
        ev = pq.read_table(pathlib.Path(r["run_dir"]) / "events.parquet").to_pandas()
        e = ev["edep_total_MeV"].to_numpy()
        row[label] = {"mean": float(e.mean()), "sem": float(e.std(ddof=1) / np.sqrt(len(e))), "n": len(e),
                      "res68": float((np.percentile(e, 84) - np.percentile(e, 16)) / 2 / np.median(e)) if np.median(e) > 0 else None,
                      "photopeak_frac": float((e > 0.6617 - 1e-3).mean()), "hit_frac": float((e > 0).mean()),
                      **warnings_in(r["run_dir"])}
    c, m = row["correct"], row["mistake"]
    row["mean_shift_pct"] = 100 * (m["mean"] / c["mean"] - 1)
    row["mean_shift_sigma"] = (m["mean"] - c["mean"]) / np.hypot(c["sem"], m["sem"])
    res[tag] = row; print(tag, json.dumps({k: row[k] for k in ("mean_shift_pct", "mean_shift_sigma")}), flush=True)
(out / "results.json").write_text(json.dumps(res, indent=1))
print("finished", flush=True)

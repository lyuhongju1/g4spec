"""Compute reference answers for the Exp 5 tasks. Usage: compute_refs.py <out_dir>"""
import copy, json, os, pathlib, sys
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
os.environ["G4SPEC_RUNS_DIR"] = str(out / "runs")
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import numpy as np, pyarrow.parquet as pq
from g4spec import runner
from tasks import reference_specs

def run(spec):
    r = runner.run(spec, wait_seconds=None)
    assert r["state"] == "completed", r
    d = pathlib.Path(r["run_dir"])
    return d, pq.read_table(d / "events.parquet").to_pandas()

def mpv_estimates(x):
    x = x[x > 0]; out = {}
    for bw, half in ((1.0, 5), (1.0, 10), (2.0, 5), (0.5, 10)):
        h, e = np.histogram(x, bins=np.arange(0, 400, bw)); c = 0.5 * (e[1:] + e[:-1]); k = int(np.argmax(h))
        s = slice(max(k - half, 0), k + half + 1); p = np.polyfit(c[s], h[s], 2); out[f"parab_bw{bw}_h{half}"] = -p[1] / (2 * p[0])
    return out

specs, res = reference_specs(), {}
d, ev = run(specs["fe_sampling"]); e = ev["edep_total_MeV"].to_numpy()
res["fe_sampling"] = {"value": 100 * e.mean() / 2000, "stat": 100 * e.std(ddof=1) / np.sqrt(len(e)) / 2000, "n": len(e)}
print("fe_sampling", res["fe_sampling"], flush=True)
for tag, cut in (("si_mpv", None), ("si_mpv_cut10um", "10 um")):
    s = copy.deepcopy(specs["si_mpv"])
    if cut: s["physics"]["production_cut"] = cut; s["name"] = "si_mpv_fine"
    d, ev = run(s); x = ev["edep_total_MeV"].to_numpy() * 1000
    est = mpv_estimates(x); vals = np.array(list(est.values()))
    res[tag] = {"value": float(np.median(vals)), "estimator_spread": [float(vals.min()), float(vals.max())], "estimates": est,
                "mean_keV": float(x.mean()), "n": len(x)}
    print(tag, res[tag]["value"], res[tag]["estimator_spread"], flush=True)
d, ev = run(specs["pb_no_interaction"]); z = (ev["edep_total_MeV"].to_numpy() == 0)
res["pb_no_interaction"] = {"value": 100 * z.mean(), "stat": 100 * np.sqrt(z.mean() * (1 - z.mean()) / len(z)), "n": len(z),
                            "analytic_narrow_beam_pct": 100 * np.exp(-0.07102 * 11.35 * 5.0)}
print("pb_no_interaction", res["pb_no_interaction"], flush=True)
d, ev = run(specs["nai_in_can"]); f = (ev["edep_total_MeV"].to_numpy() > 0.6617 - 0.001)
res["nai_in_can"] = {"value": 100 * f.mean(), "stat": 100 * np.sqrt(f.mean() * (1 - f.mean()) / len(f)), "n": len(f)}
print("nai_in_can", res["nai_in_can"], flush=True)
d, ev = run(specs["pbwo4_central"]); cells = pq.read_table(d / "cells.parquet").to_pandas()
per = cells.groupby("copy")["edep_MeV"].sum() / len(ev); central = int(per.idxmax())
c = cells[cells["copy"] == central].groupby("event")["edep_MeV"].sum().reindex(range(len(ev)), fill_value=0).to_numpy()
res["pbwo4_central"] = {"value": 100 * c.mean() / 5000, "stat": 100 * c.std(ddof=1) / np.sqrt(len(c)) / 5000, "n": len(c),
                        "central_copy": central}
print("pbwo4_central", res["pbwo4_central"], flush=True)
d, ev = run(specs["tile_in_foil"]); e = ev["edep_total_MeV"].to_numpy()
res["tile_in_foil"] = {"value": float(e.mean()), "stat": float(e.std(ddof=1) / np.sqrt(len(e))), "n": len(e)}
print("tile_in_foil", res["tile_in_foil"], flush=True)
(out / "references.json").write_text(json.dumps(res, indent=1, default=float))
print("finished", flush=True)

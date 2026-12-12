"""Reference answers for the tier-2 (Exp 6) valid tasks. Usage: compute_refs_h.py <out_dir>"""
import json, os, pathlib, sys
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
os.environ["G4SPEC_RUNS_DIR"] = str(out / "runs")
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import numpy as np, pyarrow.parquet as pq
from g4spec import runner
from tasks_h import reference_specs

specs = reference_specs(); res = {}

def run(spec):
    r = runner.run(spec, wait_seconds=None)
    assert r["state"] == "completed", r
    d = pathlib.Path(r["run_dir"])
    return d, r["summary"], pq.read_table(d / "events.parquet").to_pandas()

# calo_stochastic: sigma/E = a/sqrt(E) (+) b, least squares on the four points (and bootstrap)
E, rel, rel_err, samples = [], [], [], {}
for e in (1, 2, 4, 8):
    d, s, ev = run(specs[f"calo_{e}"]); x = ev["edep_total_MeV"].to_numpy(); samples[e] = x
    E.append(e); rel.append(x.std(ddof=1) / x.mean()); rel_err.append(rel[-1] / np.sqrt(2 * len(x)))
    print("calo", e, rel[-1], flush=True)
E, rel, rel_err = map(np.asarray, (E, rel, rel_err))

def fit(r, w):
    # r^2 = a^2/E + b^2, linear in (a^2, b^2)
    A = np.column_stack([1 / E, np.ones_like(E)]) / w[:, None]
    coef, *_ = np.linalg.lstsq(A, r ** 2 / w, rcond=None)
    return np.sqrt(max(coef[0], 0)), np.sqrt(max(coef[1], 0))
a, b = fit(rel, 2 * rel * rel_err)
a_unw, b_unw = fit(rel, np.ones_like(rel))
rng = np.random.default_rng(1); boots = []
for _ in range(300):
    rb = np.array([(lambda y: y.std(ddof=1) / y.mean())(rng.choice(samples[e], len(samples[e]))) for e in (1, 2, 4, 8)])
    boots.append(fit(rb, 2 * rb * rel_err)[0])
res["calo_stochastic"] = {"value": 100 * a, "b_pct": 100 * b, "unweighted_a": 100 * a_unw, "unweighted_b": 100 * b_unw,
                          "a_boot_std": 100 * float(np.std(boots)), "points": dict(zip(map(int, E), rel.tolist()))}
print("calo_stochastic", res["calo_stochastic"], flush=True)

# pbwo4_depth95: depth where the mean cumulative deposit reaches 95% of 10 GeV
d, s, ev = run(specs["pbwo4_depth95"])
prof = np.array(s["volumes"][0]["per_copy"]["mean_per_copy"]); cum = np.cumsum(prof) / 10000.0
edges = (np.arange(len(prof)) + 1) * 0.2  # cm, back face of each 2 mm slice
k = int(np.argmax(cum >= 0.95)); prev = cum[k - 1] if k else 0.0; z0 = edges[k] - 0.2
depth = z0 + 0.2 * (0.95 - prev) / (cum[k] - prev)
cells = pq.read_table(d / "cells.parquet").to_pandas(); n = len(ev); boots = []
mat = np.zeros((n, len(prof)))
for e_, c_, v_ in zip(cells["event"], cells["copy"], cells["edep_MeV"]): mat[e_, c_] += v_
for _ in range(300):
    p = mat[rng.integers(0, n, n)].mean(0); cu = np.cumsum(p) / 10000.0; kk = int(np.argmax(cu >= 0.95))
    pv = cu[kk - 1] if kk else 0.0; boots.append(edges[kk] - 0.2 + 0.2 * (0.95 - pv) / (cu[kk] - pv))
res["pbwo4_depth95"] = {"value": float(depth), "boot_std": float(np.std(boots)), "total_fraction": float(cum[-1])}
print("pbwo4_depth95", res["pbwo4_depth95"], flush=True)

d, s, ev = run(specs["nai_walls"]); f = (ev["edep_total_MeV"].to_numpy() > 0.6617 - 0.001)
res["nai_walls"] = {"value": 100 * f.mean(), "stat": 100 * np.sqrt(f.mean() * (1 - f.mean()) / len(f))}
print("nai_walls", res["nai_walls"], flush=True)

d, s, ev = run(specs["tilted_tile"]); x = ev["edep_total_MeV"].to_numpy()
res["tilted_tile"] = {"value": float(x.mean()), "stat": float(x.std(ddof=1) / np.sqrt(len(x)))}
print("tilted_tile", res["tilted_tile"], flush=True)

d, s, evw = run(specs["shield_wall"]); d, s, evo = run(specs["shield_open"])
w, o = evw["edep_total_MeV"].to_numpy(), evo["edep_total_MeV"].to_numpy()
ratio = w.mean() / o.mean(); err = ratio * np.hypot(w.std(ddof=1) / np.sqrt(len(w)) / w.mean(), o.std(ddof=1) / np.sqrt(len(o)) / o.mean())
res["shield_ratio"] = {"value": 100 * ratio, "stat": 100 * err, "mean_wall": float(w.mean()), "mean_open": float(o.mean())}
print("shield_ratio", res["shield_ratio"], flush=True)

(out / "references.json").write_text(json.dumps(res, indent=1, default=float))
print("finished", flush=True)

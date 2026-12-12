"""Exp 3 analysis against PDG references. Usage: analyze.py <out_dir>"""
import json, math, pathlib, sys
import numpy as np, pyarrow.parquet as pq
from scipy import optimize, special

out = pathlib.Path(sys.argv[1]); R = json.loads((out / "results.json").read_text())
report = {}

# --- 1. Muon most probable energy loss, PDG RPP eq. 34.12 (Landau-Vavilov-Bichsel)
K, ME, MMU, J = 0.307075, 0.51099895, 105.6583755, 0.200
ZA, I, RHO = 0.53768, 68.7e-6, 1.060                          # polystyrene, PDG
C, X0S, X1S, A, KS = 3.2999, 0.1647, 2.5031, 0.16454, 3.2224   # Sternheimer, polystyrene
def delta(bg):
    x = math.log10(bg)
    if x >= X1S: return 2 * math.log(10) * x - C
    if x >= X0S: return 2 * math.log(10) * x - C + A * (X1S - x) ** KS
    return 0.0
def mpv(T, thick_cm=1.0):
    g = 1 + T / MMU; b2 = 1 - 1 / g ** 2; bg = math.sqrt(g * g - 1)
    xi = K / 2 * ZA * thick_cm * RHO / b2
    return xi * (math.log(2 * ME * bg ** 2 / I) + math.log(xi / I) + J - b2 - delta(bg))
def sim_mpv(x, rng=np.random.default_rng(3)):
    def peak(v):
        h, e = np.histogram(v, bins=np.arange(0.5, 4.0, 0.02)); c = 0.5 * (e[1:] + e[:-1]); k = int(np.argmax(h))
        s = slice(max(k - 7, 0), k + 8); p = np.polyfit(c[s], h[s], 2); return -p[1] / (2 * p[0])
    return peak(x), float(np.std([peak(rng.choice(x, len(x))) for _ in range(300)]))
report["muon"] = []
for tag, T in (("muon_1GeV", 1000.0), ("muon_10GeV", 10000.0), ("muon_100GeV", 100000.0)):
    ev = pq.read_table(pathlib.Path(R[tag]["run_dir"]) / "events.parquet").to_pandas()
    m, dm = sim_mpv(ev["edep_total_MeV"].to_numpy())
    report["muon"].append({"T_MeV": T, "pdg_mpv_MeV": mpv(T), "sim_mpv_MeV": m, "sim_mpv_err": dm,
                           "rel_diff": m / mpv(T) - 1, "sim_mean_MeV": float(ev["edep_total_MeV"].mean())})

# --- 2. Longitudinal profile in lead
EC_PB = 7.43
def gamma_profile(t, E, a, b): return E * b * (b * t) ** (a - 1) * np.exp(-b * t) / special.gamma(a)
report["longitudinal"] = []
for tag, E in (("pb_long_1GeV", 1000.0), ("pb_long_10GeV", 10000.0)):
    s = R[tag]["summary"]; pc = s["volumes"][0]["per_copy"]; y = np.array(pc["mean_per_copy"]) / 0.5  # MeV per X0
    t = (np.arange(len(y)) + 0.5) * 0.5
    p, cov = optimize.curve_fit(gamma_profile, t, y, p0=[E, 4.0, 0.5], maxfev=20000)
    a, b = p[1], p[2]; tmax = (a - 1) / b
    J_ = np.array([0, -(1) / b * 0 + 1 / b, -(a - 1) / b ** 2]); tmax_err = float(np.sqrt(J_ @ cov @ J_))
    report["longitudinal"].append({"E_MeV": E, "fit_a": a, "fit_b": b, "tmax_X0": tmax, "tmax_err": tmax_err,
                                   "pdg_tmax_X0": math.log(E / EC_PB) - 0.5, "argmax_X0": float(t[np.argmax(y)]),
                                   "contained_fraction": s["total"]["fraction_of_beam_energy"]})

# --- 3. Lateral containment in lead
s = R["pb_lat_10GeV"]["summary"]; vols = {v["name"]: v["mean"] for v in s["volumes"]}
ring = np.array([vols[f"ring{k:02d}"] for k in range(20)]); total = ring.sum() + vols["outer"]
r = (np.arange(20) + 1) * 0.25; cum = np.cumsum(ring) / total
report["lateral"] = {"r_over_RM": r.tolist(), "containment": cum.tolist(),
                     "within_1RM": float(np.interp(1.0, r, cum)), "within_2RM": float(np.interp(2.0, r, cum)),
                     "within_3.5RM": float(np.interp(3.5, r, cum)),
                     "r90_RM": float(np.interp(0.90, cum, r)), "r95_RM": float(np.interp(0.95, cum, r)),
                     "visible_fraction_total": float(total / 10000.0)}
(out / "report.json").write_text(json.dumps(report, indent=1))
print(json.dumps(report, indent=1)[:4000])

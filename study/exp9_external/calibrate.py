"""Exp 9 calibration: simulate each drawn table-based candidate with a correct setup (g4spec, Geant4 11.4.1,
FTFP_BERT, 0.7 mm cut, vacuum world) and compare with its NIST key.

Usage: calibrate.py <candidates.json> <out_dir> [workers]

Selection rule (fixed in design before this ran): family relative tolerances TOL; a candidate is kept only if the
simulated value lies within TOL/2 of its NIST key, so that a correct simulation passes with margin. Candidates are
taken in their drawn order until the family quota is met.
"""
import json, os, pathlib, sys, traceback
from concurrent.futures import ProcessPoolExecutor, as_completed

TOL = {"F1": 0.03, "F2": 0.04, "F3": 0.04, "F4": 0.03}
QUOTA = {"F1": 8, "F2": 5, "F3": 7, "F4": 8}
EVENTS = {"F1": 4000, "F2": 4000, "F3": 4000, "F4": 200000}
if os.environ.get("CAL_SMOKE"):
    EVENTS = {k: max(50, v // 200) for k, v in EVENTS.items()}
NSLICE = 260


def spec_for(c: dict, seed: int) -> dict:
    fam = c["family"]; mat = c["material"]
    if fam in ("F1", "F2"):
        depth = c["key_cm"]; total = 1.3 * depth; pitch = total / NSLICE; lat = max(2 * depth, 1.0)
        vol = {"name": "slice", "shape": {"type": "box", "size": [f"{lat} cm", f"{lat} cm", f"{pitch} cm"]},
               "material": mat, "position": [0, 0, f"{pitch / 2} cm"],
               "repeat": {"count": NSLICE, "pitch": f"{pitch} cm", "axis": "z", "anchor": "first"}, "sensitive": True}
        world = [f"{3 * lat} cm", f"{3 * lat} cm", f"{3 * total + 2} cm"]; z0 = f"-{0.5} cm"
    else:
        t = c["thickness_cm"]; lat = max(4 * t, 1.0) if fam == "F3" else max(20.0, 2 * t)
        vol = {"name": "layer", "shape": {"type": "box", "size": [f"{lat} cm", f"{lat} cm", f"{t} cm"]}, "material": mat,
               "position": [0, 0, f"{t / 2} cm"], "sensitive": True}
        world = [f"{3 * lat} cm", f"{3 * lat} cm", f"{3 * t + 2} cm"]; z0 = "-0.5 cm"
    part = c.get("particle", "gamma"); e = c["energy_MeV"]
    return {"name": f"cal_{fam}_{mat}", "world": {"material": "G4_Galactic", "size": world},
            "volumes": [vol], "source": {"particle": part, "energy": f"{e} MeV", "position": [0, 0, z0], "direction": [0, 0, 1]},
            "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": EVENTS[fam], "seed": seed}}


def measure(c: dict, seed: int, out: str) -> dict:
    os.environ["G4SPEC_RUNS_DIR"] = out
    import numpy as np, pyarrow.parquet as pq
    from g4spec import runner
    spec = spec_for(c, seed)
    r = runner.run(spec, wait_seconds=None)
    if r["state"] != "completed":
        return {**c, "error": str(r)[:500]}
    d = pathlib.Path(r["run_dir"]); s = r["summary"]; fam = c["family"]
    if fam in ("F1", "F2"):
        prof = np.array(s["volumes"][0]["per_copy"]["mean_per_copy"], float)
        pitch = 1.3 * c["key_cm"] / NSLICE
        k = int(np.argmax(prof)); m = prof[k]
        j = k + int(np.argmax(prof[k:] < 0.8 * m))       # first bin beyond the peak below 80%
        # linear interpolation between bin centres j-1 and j
        z1, z2 = (j - 0.5) * pitch, (j + 0.5) * pitch; y1, y2 = prof[j - 1], prof[j]
        val = z1 + (0.8 * m - y1) * (z2 - z1) / (y2 - y1)
        key = c["key_cm"]; extra = {"peak_cm": (k + 0.5) * pitch}
    elif fam == "F3":
        x = pq.read_table(d / "events.parquet").to_pandas()["edep_total_MeV"].to_numpy()
        val = float(x.sum() / EVENTS[fam]); key = c["key_MeV"]; extra = {"rows": len(x)}
    else:
        x = pq.read_table(d / "events.parquet").to_pandas()["edep_total_MeV"].to_numpy()
        val = 100.0 * float((x > 0).sum()) / EVENTS[fam]; key = c["key_pct"]; extra = {"rows": len(x)}
    dev = val / key - 1
    return {**c, "sim": float(val), "dev": float(dev), "pass": bool(abs(dev) <= TOL[fam] / 2), **extra}


def main():
    cand = json.loads(pathlib.Path(sys.argv[1]).read_text()); out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    jobs = [(c, 9000 + 100 * i + j) for i, fam in enumerate(sorted(cand)) for j, c in enumerate(cand[fam])]
    if os.environ.get("CAL_SMOKE"):
        jobs = [j for j in jobs if j[0] is cand[j[0]["family"]][0]]
    res = []
    with ProcessPoolExecutor(workers) as ex:
        futs = {ex.submit(measure, c, seed, str(out / "runs")): c for c, seed in jobs}
        for f in as_completed(futs):
            try:
                r = f.result()
            except Exception:
                r = {**futs[f], "error": traceback.format_exc()[-800:]}
            res.append(r)
            print(r["family"], r["material"], r.get("sim"), r.get("dev"), r.get("pass"), r.get("error", "")[:200], flush=True)
    sel = {}
    for fam in sorted(cand):
        rows = [r for r in res if r["family"] == fam]
        rows.sort(key=lambda r: [i for i, c in enumerate(cand[fam]) if c["material"] == r["material"]][0])
        sel[fam] = [r for r in rows if r.get("pass")][:QUOTA[fam]]
        print(fam, "kept", len(sel[fam]), "of quota", QUOTA[fam], "| calibrated", len(rows))
    (out / "calibration.json").write_text(json.dumps({"tol": TOL, "quota": QUOTA, "all": res, "selected": sel}, indent=1))


if __name__ == "__main__":
    main()

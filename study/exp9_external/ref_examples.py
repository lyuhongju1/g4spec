"""Exp 9 references for the Geant4-example tasks (family F5), computed with g4spec at high statistics.

Usage: ref_examples.py <out_dir> [workers]
Each setup follows the example's source code (Geant4 v11.3.0 examples, see g4examples/) as described in tasks_e.py.
"""
import json, os, pathlib, sys
from concurrent.futures import ProcessPoolExecutor

X0_PBWO4_CM = 0.8924531918881138          # Geant4's G4_PbWO4 radiation length (g4_densities / pybind)


def specs() -> dict:
    s = {}
    # B4a: 10 x (10 mm Pb + 5 mm liquid argon), 10 x 10 cm, centred; vacuum world 12 x 12 x 18 cm; 300 MeV e- from z = -90 mm
    s["b4a_gap"] = {
        "name": "b4a", "materials": {"liquidArgon": {"density": "1.390 g/cm3", "formula": {"Ar": 1}, "state": "liquid"}},
        "world": {"material": "G4_Galactic", "size": ["12 cm", "12 cm", "18 cm"]},
        "volumes": [
            {"name": "absorber", "shape": {"type": "box", "size": ["10 cm", "10 cm", "10 mm"]}, "material": "G4_Pb",
             "position": [0, 0, "-70 mm"], "repeat": {"count": 10, "pitch": "15 mm", "axis": "z", "anchor": "first"}},
            {"name": "gap", "shape": {"type": "box", "size": ["10 cm", "10 cm", "5 mm"]}, "material": "liquidArgon",
             "position": [0, 0, "-62.5 mm"], "repeat": {"count": 10, "pitch": "15 mm", "axis": "z", "anchor": "first"},
             "sensitive": True}],
        "source": {"particle": "e-", "energy": "300 MeV", "position": [0, 0, "-89.99 mm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": 40000, "seed": 9501}}
    # TestEm2: PbWO4 cylinder L = 20 X0, R = 5 X0; 5 GeV e- on the front face; cut 1 mm; outside is vacuum
    L, R = 20 * X0_PBWO4_CM, 5 * X0_PBWO4_CM
    s["testem2_containment"] = {
        "name": "testem2", "world": {"material": "G4_Galactic", "size": [f"{2 * R + 2} cm", f"{2 * R + 2} cm", f"{L + 4} cm"]},
        "volumes": [{"name": "ecal", "shape": {"type": "tube", "rmax": f"{R} cm", "length": f"{L} cm"}, "material": "G4_PbWO4",
                     "position": [0, 0, 0], "sensitive": True}],
        "source": {"particle": "e-", "energy": "5 GeV", "position": [0, 0, f"{-L / 2 - 1e-4} cm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "1 mm"}, "run": {"events": 20000, "seed": 9502}}
    # TestEm3: 50 x (2.3 mm Pb + 5.7 mm G4_lAr), 40 x 40 cm, centred; vacuum world 48 x 48 x 48 cm; 1 GeV e- from z = -24 cm
    s["testem3_lar"] = {
        "name": "testem3", "world": {"material": "G4_Galactic", "size": ["48 cm", "48 cm", "48 cm"]},
        "volumes": [
            {"name": "lead", "shape": {"type": "box", "size": ["40 cm", "40 cm", "2.3 mm"]}, "material": "G4_Pb",
             "position": [0, 0, "-198.85 mm"], "repeat": {"count": 50, "pitch": "8 mm", "axis": "z", "anchor": "first"}},
            {"name": "lar", "shape": {"type": "box", "size": ["40 cm", "40 cm", "5.7 mm"]}, "material": "G4_lAr",
             "position": [0, 0, "-194.85 mm"], "repeat": {"count": 50, "pitch": "8 mm", "axis": "z", "anchor": "first"},
             "sensitive": True}],
        "source": {"particle": "e-", "energy": "1 GeV", "position": [0, 0, "-239.99 mm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "1 mm"}, "run": {"events": 20000, "seed": 9503}}
    # TestEm11: Si 1 mm thick, 1 x 1 mm across; 500 keV e- on the centre of the front face; EM option 3; cut 1 mm
    s["testem11_si"] = {
        "name": "testem11", "world": {"material": "G4_Galactic", "size": ["1 cm", "1 cm", "1 cm"]},
        "volumes": [{"name": "si", "shape": {"type": "box", "size": ["1 mm", "1 mm", "1 mm"]}, "material": "G4_Si",
                     "position": [0, 0, "0.5 mm"], "sensitive": True}],
        "source": {"particle": "e-", "energy": "500 keV", "position": [0, 0, "-1 um"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT_EMY", "production_cut": "1 mm"}, "run": {"events": 400000, "seed": 9504}}
    return s


def run_one(name: str, spec: dict, out: str) -> dict:
    os.environ["G4SPEC_RUNS_DIR"] = out
    import numpy as np, pyarrow.parquet as pq
    from g4spec import runner
    r = runner.run(spec, wait_seconds=None)
    if r["state"] != "completed":
        return {"task": name, "error": str(r)[:800]}
    x = pq.read_table(pathlib.Path(r["run_dir"]) / "events.parquet").to_pandas()["edep_total_MeV"].to_numpy()
    n = spec["run"]["events"]; x = np.concatenate([x, np.zeros(n - len(x))])
    mean, sem = float(x.mean()), float(x.std(ddof=1) / np.sqrt(n))
    E = {"testem2_containment": 5000.0}.get(name)
    if E:   # percent of the beam energy
        mean, sem = 100 * mean / E, 100 * sem / E
    if name == "testem11_si":  # keV
        mean, sem = 1000 * mean, 1000 * sem
    return {"task": name, "value": mean, "stat": sem, "events": n, "run_dir": r["run_dir"]}


def main():
    out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    sp = specs()
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(run_one, sp.keys(), sp.values(), [str(out / "runs")] * len(sp)))
    for r in res:
        print(r, flush=True)
    (out / "references_examples.json").write_text(json.dumps({r["task"]: r for r in res}, indent=1))


if __name__ == "__main__":
    main()

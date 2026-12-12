"""Exp 3: physics through g4spec against external references. Usage: python run_physics.py <repo> <out_dir>"""
import json, os, pathlib, sys
repo, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
os.environ["G4SPEC_RUNS_DIR"] = str(out / "runs")
sys.path.insert(0, str(repo / "src"))
from g4spec import runner

X0_PB, RM_PB = 5.612, 16.02   # mm, PDG
results = {}

def go(tag, spec):
    r = runner.run(spec, wait_seconds=None)
    assert r["state"] == "completed", r
    results[tag] = {"run_dir": r["run_dir"], "summary": r["summary"]}
    print(tag, "done", flush=True)

# 1. Muon in 1 cm polystyrene, several momenta
for e in ("1 GeV", "10 GeV", "100 GeV"):
    go(f"muon_{e.replace(' ', '')}", {
        "name": "muon_tile", "world": {"material": "G4_Galactic", "size": ["50 cm", "50 cm", "50 cm"]},
        "volumes": [{"name": "tile", "shape": {"type": "box", "size": ["30 cm", "30 cm", "1 cm"]},
                     "material": "G4_POLYSTYRENE", "position": [0, 0, 0], "sensitive": True}],
        "source": {"particle": "mu-", "energy": e, "position": [0, 0, "-20 cm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.1 mm"}, "run": {"events": 20000, "seed": 11}})

# 2. Longitudinal profile in lead, 0.5 X0 slices, 40 X0 deep, 40 cm wide
for e, n in (("1 GeV", 1000), ("10 GeV", 300)):
    go(f"pb_long_{e.replace(' ', '')}", {
        "name": "pb_long", "world": {"material": "G4_Galactic", "size": ["1 m", "1 m", "1 m"]},
        "volumes": [{"name": "slice", "shape": {"type": "box", "size": ["40 cm", "40 cm", f"{X0_PB / 2} mm"]},
                     "material": "G4_Pb", "position": [0, 0, f"{X0_PB / 4} mm"],
                     "repeat": {"count": 80, "pitch": f"{X0_PB / 2} mm", "axis": "z", "anchor": "first"},
                     "sensitive": True}],
        "source": {"particle": "e-", "energy": e, "position": [0, 0, "-5 cm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": n, "seed": 12}})

# 3. Lateral containment in lead: concentric rings of 0.25 R_M out to 5 R_M, 40 X0 deep
rings = []
for k in range(20):
    rmin, rmax = k * 0.25 * RM_PB, (k + 1) * 0.25 * RM_PB
    shape = {"type": "tube", "rmax": f"{rmax} mm", "length": f"{40 * X0_PB} mm"}
    if rmin > 0: shape["rmin"] = f"{rmin} mm"
    rings.append({"name": f"ring{k:02d}", "shape": shape, "material": "G4_Pb",
                  "position": [0, 0, f"{20 * X0_PB} mm"], "sensitive": True})
rings.append({"name": "outer", "shape": {"type": "tube", "rmin": f"{5 * RM_PB} mm", "rmax": "40 cm", "length": f"{40 * X0_PB} mm"},
              "material": "G4_Pb", "position": [0, 0, f"{20 * X0_PB} mm"], "sensitive": True})
go("pb_lat_10GeV", {
    "name": "pb_lat", "world": {"material": "G4_Galactic", "size": ["1 m", "1 m", "1 m"]}, "volumes": rings,
    "source": {"particle": "e-", "energy": "10 GeV", "position": [0, 0, "-5 cm"], "direction": [0, 0, 1]},
    "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": 300, "seed": 13}})

(out / "results.json").write_text(json.dumps(results, indent=1, default=str))
print("finished", flush=True)

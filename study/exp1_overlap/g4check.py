"""Exp 1b: Geant4's own verdict. Usage: python g4check.py <repo> <spec.json> <resolution>
Compiles the spec to GDML WITHOUT g4spec validation, loads it with G4GDMLParser and runs
G4VPhysicalVolume::CheckOverlaps on every placement (all copies, no sampling). Prints one JSON line."""
import json, os, pathlib, sys, tempfile, time
repo, spec_path, res = pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
sys.path.insert(0, str(repo / "src"))
from g4spec.spec import load_spec
from g4spec.gdml import compile_gdml
spec, issues = load_spec(json.loads(pathlib.Path(spec_path).read_text()))
gdml = compile_gdml(spec, check=False)
tmp = pathlib.Path(tempfile.mkdtemp()) / "g.gdml"; tmp.write_text(gdml, newline="\n")
import geant4_pybind as g4
parser = g4.G4GDMLParser(); parser.Read(str(tmp), False)
world = parser.GetWorldVolume()
t0 = time.perf_counter(); bad = []; n = 0
stack = [world.GetLogicalVolume()]; seen = set()
while stack:
    lv = stack.pop()
    if str(lv.GetName()) in seen: continue
    seen.add(str(lv.GetName()))
    for i in range(lv.GetNoDaughters()):
        pv = lv.GetDaughter(i); n += 1
        if pv.CheckOverlaps(res, 0.0, False, 1):
            bad.append(f"{pv.GetName()}#{pv.GetCopyNo()}")
        stack.append(pv.GetLogicalVolume())
print("RESULT " + json.dumps({"g4_overlap": bool(bad), "n_bad": len(bad), "bad": bad[:10], "placements": n,
                              "check_s": time.perf_counter() - t0}), flush=True)

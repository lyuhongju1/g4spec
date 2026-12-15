"""Exp 13 importer test: specs from exp1_overlap with known verdicts are compiled to GDML without validation, read
back by g4spec_on_gdml.py, and the overlap/containment verdict compared with g4spec's native validation of the same
spec. Usage: test_import.py <g4spec src> <python with geant4> <n per set> <out.json>"""
import json, pathlib, random, subprocess, sys, tempfile
src, py, n, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
sys.path.insert(0, src)
from g4spec.spec import load_spec
from g4spec.gdml import compile_gdml
from g4spec.validate import validate
HERE = pathlib.Path(__file__).parent; EXP1 = pathlib.Path(src).parent / "study" / "exp1_overlap"
GEOM = {"VOLUME_OVERLAP", "VOLUME_OUTSIDE_PARENT"}
rows = []
for name in ("mutants.jsonl", "final.jsonl"):
    lines = EXP1.joinpath(name).read_text().splitlines(); random.Random(20261215).shuffle(lines)
    for line in lines[:n]:
        rec = json.loads(line); spec, _ = load_spec(rec["spec"])
        native = sorted({i.code for i in validate(spec).issues if i.code in GEOM})
        d = pathlib.Path(tempfile.mkdtemp()); g = d / "g.gdml"; g.write_text(compile_gdml(spec, check=False), newline="\n")
        subprocess.run([py, "-I", str(HERE / "g4spec_on_gdml.py"), src, str(g), str(d / "r.json")], capture_output=True)
        r = json.loads((d / "r.json").read_text())
        imported = sorted({i["code"] for i in r["issues"] if i["code"] in GEOM})
        rows.append({"set": name, "id": rec["id"], "native": native, "imported": imported, "agree": native == imported,
                     "skipped": r["stats"].get("skipped_unsupported_solid", 0)})
json.dump(rows, open(out, "w"), indent=1)
for s in ("mutants.jsonl", "final.jsonl"):
    x = [r for r in rows if r["set"] == s]
    print(s, "agree", sum(r["agree"] for r in x), "of", len(x), "| native flagged", sum(bool(r["native"]) for r in x),
          "| skipped solids", sum(r["skipped"] for r in x))
for r in rows:
    if not r["agree"]: print("DISAGREE", r)

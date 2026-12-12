"""Re-run g4spec validation on stored mutants (for a new g4spec version). Usage: revalidate.py <repo> <in.jsonl> <out.jsonl>"""
import json, pathlib, sys, time
repo = pathlib.Path(sys.argv[1]); sys.path.insert(0, str(repo / "src"))
from g4spec.validate import validate
GEOM = {"VOLUME_OVERLAP", "VOLUME_OUTSIDE_PARENT"}
with open(sys.argv[3], "w") as fh:
    for line in open(sys.argv[2]):
        r = json.loads(line)
        t0 = time.perf_counter(); rep = validate(r["spec"]); r["validate_s"] = time.perf_counter() - t0
        r["g4spec_errors"] = sorted({i.code for i in rep.issues if i.severity == "error"})
        r["g4spec_geom"] = bool(GEOM & set(r["g4spec_errors"]))
        fh.write(json.dumps(r) + "\n")

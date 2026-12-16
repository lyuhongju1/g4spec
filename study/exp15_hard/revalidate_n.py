"""Exp 11 secondary measure: re-validate, with g4spec's normal checks, every spec that an agent actually ran
(work/g4spec_runs/*/spec.input.txt). Run with the g4spec environment's python and -I, so the check-off layer is not
loaded. Usage: revalidate_n.py <runs_dir> [<runs_dir> ...]; writes revalidated_n.json next to the first runs_dir."""
import json, pathlib, sys
from g4spec.validate import validate

out = {}
for d in sys.argv[1:]:
    for run in sorted(pathlib.Path(d).glob("*/result.json")):
        specs = sorted(run.parent.glob("work/g4spec_runs/*/spec.input.txt"))
        rows = []
        for s in specs:
            rep = validate(s.read_text(encoding="utf-8"))
            rows.append({"run_dir": s.parent.name, "mode": json.loads((s.parent / "job.json").read_text(encoding="utf-8")).get("mode")
                         if (s.parent / "job.json").exists() else None,
                         "errors": sorted({i.code for i in rep.errors}), "warnings": sorted({i.code for i in rep.warnings})})
        out[run.parent.name] = rows
dest = pathlib.Path(sys.argv[1]).parent / "revalidated_n.json"
json.dump(out, open(dest, "w"), indent=1)
n_err = sum(any(r["errors"] for r in v) for v in out.values())
print("wrote", dest, len(out), "runs;", n_err, "ran at least one spec with errors")

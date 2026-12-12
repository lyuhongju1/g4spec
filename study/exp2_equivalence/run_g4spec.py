"""Exp 2: the same calorimeter through g4spec. Usage: run_g4spec.py <repo> <events> <seed> <runs_dir>"""
import os, pathlib, sys, json
repo = pathlib.Path(sys.argv[1]); os.environ["G4SPEC_RUNS_DIR"] = sys.argv[4]
sys.path.insert(0, str(repo / "src"))
from g4spec import runner, cli
from g4spec.spec import parse_text
spec = parse_text(cli.example_text("sampling_calorimeter"))
spec["run"] = {"events": int(sys.argv[2]), "seed": int(sys.argv[3])}
r = runner.run(spec)
assert r["state"] == "completed", r
print("RESULT " + json.dumps({"run_dir": r["run_dir"], "timing": r["summary"].get("timing")}), flush=True)

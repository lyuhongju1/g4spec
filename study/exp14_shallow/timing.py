import os, pathlib, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import lowprio  # noqa
repo = pathlib.Path(sys.argv[1]); out = pathlib.Path(sys.argv[2]); os.environ["G4SPEC_RUNS_DIR"] = str(out)
sys.path.insert(0, str(repo / "src"))
from g4spec import runner, cli
from g4spec.spec import parse_text
for name, n in (("sampling_calorimeter", 50), ("shielded_scintillator", 2000), ("crystal_calorimeter", 20), ("silicon_telescope", 200)):
    s = parse_text(cli.example_text(name)); s["run"] = {"events": n, "seed": 5}
    t = time.time(); r = runner.run(s, native_overlap_check=False)
    print(name, n, r["state"], round(time.time() - t, 1), "s", round((time.time() - t) / n * 1000, 2), "ms/event", flush=True)

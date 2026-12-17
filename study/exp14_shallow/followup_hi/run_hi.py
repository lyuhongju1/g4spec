"""Exploratory follow-up (see PLAN.md). Usage: run_hi.py <g4spec repo> <out dir>. Resumable."""
import json, os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent)); import lowprio  # noqa: F401
repo, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
os.environ["G4SPEC_RUNS_DIR"] = str(out / "runs")
sys.path.insert(0, str(repo / "src"))
from g4spec import runner, cli
from g4spec.spec import parse_text
import pyarrow.parquet as pq
N = 50000
mm = lambda x: f"{x:.9f} mm"
def a1(d):
    s = parse_text(cli.example_text("sampling_calorimeter")); s["run"] = {"events": N}
    if d: s["volumes"][1]["position"] = [0, 0, mm(4 - d)]
    return s
ARMS = [("correct", 0.0, 500), ("null", 0.0, 501), ("d1um", 0.001, 502), ("d10um", 0.01, 503), ("d100um", 0.1, 504)]
res = out / "results.jsonl"
done = {json.loads(l)["arm"] for l in res.read_text().splitlines() if l.strip()} if res.exists() else set()
for arm, d, seed in ARMS:
    if arm in done: continue
    s = a1(d); s["run"]["seed"] = seed
    r = runner.run(s, allow_overlaps=d > 0, native_overlap_check=False)
    rec = {"arm": arm, "depth_mm": d, "seed": seed, "state": r["state"], "run_dir": str(r.get("run_dir"))}
    if r["state"] == "completed":
        ev = pq.read_table(pathlib.Path(r["run_dir"]) / "events.parquet").to_pandas()
        rec["n"] = len(ev); rec["edep_total_MeV"] = ev["edep_total_MeV"].astype(float).tolist()
    else:
        rec["error"] = str(r)[:2000]
    with res.open("a") as fh: fh.write(json.dumps(rec) + "\n")
    print(arm, rec["state"], rec.get("n"), flush=True)
print("finished", flush=True)

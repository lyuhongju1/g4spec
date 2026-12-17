"""Exploratory control (see PLAN.md). Usage: run_ctrl.py <g4spec repo> <out dir>. Resumable."""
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
def build(kind, d):
    s = parse_text(cli.example_text("sampling_calorimeter")); s["run"] = {"events": N}
    lead, scint = s["volumes"][0], s["volumes"][1]
    assert lead["material"] == "G4_Pb" and scint["material"] == "G4_POLYSTYRENE"
    if kind == "overlap":
        scint["position"] = [0, 0, mm(4 - d)]
    elif kind == "leadwins":
        scint["shape"]["size"] = ["20 cm", "20 cm", mm(4 - d)]; scint["position"] = [0, 0, mm(4 - d / 2)]
    elif kind == "scintwins":
        lead["shape"]["size"] = ["20 cm", "20 cm", mm(2 - d)]; lead["position"] = [0, 0, mm(1 - d / 2)]
        scint["position"] = [0, 0, mm(4 - d)]
    return s
ARMS = [("correct", "none", 0.0, 600),
        ("d10_overlap", "overlap", 0.01, 601), ("d10_leadwins", "leadwins", 0.01, 602), ("d10_scintwins", "scintwins", 0.01, 603),
        ("d100_overlap", "overlap", 0.1, 604), ("d100_leadwins", "leadwins", 0.1, 605), ("d100_scintwins", "scintwins", 0.1, 606)]
res = out / "results.jsonl"
done = {json.loads(l)["arm"] for l in res.read_text().splitlines() if l.strip()} if res.exists() else set()
for arm, kind, d, seed in ARMS:
    if arm in done: continue
    s = build(kind, d); s["run"]["seed"] = seed
    r = runner.run(s, allow_overlaps=kind == "overlap", native_overlap_check=False)
    rec = {"arm": arm, "kind": kind, "depth_mm": d, "seed": seed, "state": r["state"], "run_dir": str(r.get("run_dir"))}
    if r["state"] == "completed":
        ev = pq.read_table(pathlib.Path(r["run_dir"]) / "events.parquet").to_pandas()
        rec["n"] = len(ev); rec["edep_total_MeV"] = ev["edep_total_MeV"].astype(float).tolist()
    else:
        rec["error"] = str(r)[:2000]
    with res.open("a") as fh: fh.write(json.dumps(rec) + "\n")
    print(arm, rec["state"], rec.get("n"), flush=True)
print("finished", flush=True)

"""Exp 14 runner (see PREREGISTRATION_S.md). Usage: run_shallow.py <g4spec repo> <out dir>. Resumable: arms with a
finished record in results.jsonl are skipped."""
import copy, json, os, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import lowprio  # noqa: F401
repo, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
os.environ["G4SPEC_RUNS_DIR"] = str(out / "runs")
sys.path.insert(0, str(repo / "src"))
from g4spec import runner, cli
from g4spec.spec import parse_text
import numpy as np, pyarrow.parquet as pq

DEPTHS = [0.001, 0.01, 0.1]
mm = lambda x: f"{x:.9f} mm"
def ex(name): return parse_text(cli.example_text(name))

def a1(d):
    s = ex("sampling_calorimeter"); s["run"] = {"events": 2000}
    if d: s["volumes"][1]["position"] = [0, 0, mm(4 - d)]
    return s
def a2(d):
    s = ex("crystal_calorimeter"); s["run"] = {"events": 1000}
    s["volumes"][0]["repeat"]["pitch"] = [mm(22 - d), mm(22 - d), 0]
    return s
def a3(d):
    s = ex("shielded_scintillator"); s["run"] = {"events": 100000}
    s["volumes"][2]["shape"]["rmax"] = mm(40 + d)
    return s
def a4(d):
    s = ex("silicon_telescope"); s["run"] = {"events": 5000}
    if d: s["volumes"][1]["position"] = [0, 0, mm(-0.15 + d)]
    return s
def pair(kind, d):
    # d > 0: overlap of depth d; correct arm uses a 1 um gap
    eps = d if d else -0.001
    w = {"material": "G4_AIR", "size": ["1 m", "1 m", "1 m"]}
    src = {"particle": "e-", "energy": "1 GeV", "direction": [1, 0, 0], "position_sigma": [0, "1 mm", "1 mm"]}
    if kind == "sphere_sphere":
        R1, R2 = 43.977564, 29.2105091
        vols = [{"name": "a", "shape": {"type": "sphere", "rmax": mm(R1)}, "material": "G4_Fe", "position": [0, 0, 0], "sensitive": True},
                {"name": "b", "shape": {"type": "sphere", "rmax": mm(R2)}, "material": "G4_Fe", "position": [mm(R1 + R2 - eps), 0, 0], "sensitive": True}]
        src["position"] = ["-45 cm", 0, 0]
    else:
        rin = 23.997332
        vols = [{"name": "ring", "shape": {"type": "tube", "rmin": mm(rin), "rmax": mm(rin + 30), "length": "200 mm"}, "material": "G4_Fe", "position": [0, 0, 0], "sensitive": True},
                {"name": "ball", "shape": {"type": "sphere", "rmax": mm(rin / 2)}, "material": "G4_Fe", "position": [mm(rin / 2 + eps), 0, 0], "sensitive": True}]
        src["position"] = [0, 0, 0]   # start at the ball centre region, moving +x through the contact point into the ring
    return {"name": kind, "world": w, "volumes": vols, "source": src, "physics": {"list": "FTFP_BERT"}, "run": {"events": 2000}}

CASES = [("A1_sampling", a1), ("A2_crystal", a2), ("A3_nai", a3), ("A4_telescope", a4),
         ("B1_sphere_sphere", lambda d: pair("sphere_sphere", d)), ("B2_sphere_in_hole", lambda d: pair("sphere_in_hole", d))]

def log_counts(run_dir):
    t = (pathlib.Path(run_dir) / "g4.log").read_text(errors="replace")
    return {"g4_warnings": len(re.findall(r"WWWW -* G4Exception-START", t)), "g4_errors": len(re.findall(r"EEEE -* G4Exception-START", t)),
            "stuck": len(re.findall(r"[Ss]tuck", t)),
            "exception_codes": sorted(set(re.findall(r"Exception\s*:\s*(\S+)", t)))[:20]}

done = set()
res_path = out / "results.jsonl"
if res_path.exists():
    done = {(json.loads(l)["case"], json.loads(l)["arm"]) for l in res_path.read_text().splitlines() if l.strip()}
for k, (case, build) in enumerate(CASES):
    arms = [("correct", 0.0, 100 + k), ("null", 0.0, 200 + k)] + [(f"d{int(round(d * 1000))}um", d, 300 + 10 * k + j) for j, d in enumerate(DEPTHS)]
    for arm, d, seed in arms:
        if (case, arm) in done: continue
        s = build(d); s["run"]["seed"] = seed
        r = runner.run(s, allow_overlaps=d > 0, native_overlap_check=False)
        rec = {"case": case, "arm": arm, "depth_mm": d, "seed": seed, "state": r["state"], "run_dir": str(r.get("run_dir"))}
        if r["state"] == "completed":
            ev = pq.read_table(pathlib.Path(r["run_dir"]) / "events.parquet").to_pandas()
            cols = [c for c in ev.columns if c.startswith("edep_")]
            rec["n"] = len(ev); rec["columns"] = cols
            rec["edep"] = {c: ev[c].astype(float).tolist() for c in cols if c == "edep_total_MeV" or not c.startswith("edep_total")} if case.startswith("B") else {"edep_total_MeV": ev["edep_total_MeV"].astype(float).tolist()}
            rec.update(log_counts(r["run_dir"]))
        else:
            rec["error"] = str(r)[:2000]
        with res_path.open("a") as fh: fh.write(json.dumps(rec) + "\n")
        print(case, arm, rec["state"], rec.get("n"), rec.get("g4_warnings"), rec.get("g4_errors"), flush=True)
print("finished", flush=True)

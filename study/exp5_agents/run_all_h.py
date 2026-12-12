"""Run the pre-registered Exp 6 (tier 2) design in a fixed random order. Usage: run_all_h.py <out_dir>"""
import itertools, pathlib, random, subprocess, sys

HERE = pathlib.Path(__file__).parent
PY = r"C:\Users\lyuho\Downloads\g4spec-paper\.venv-harness\Scripts\python.exe"
MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
ARMS = ["raw", "g4spec"]
TASKS = ["calo_stochastic", "pbwo4_depth95", "nai_walls", "tilted_tile", "shield_ratio", "stack_overlap", "crossed_pipes"]
REPS = range(4)

out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
jobs = list(itertools.product(MODELS, ARMS, TASKS, REPS))
random.Random(20261210).shuffle(jobs)
log = open(out / "run_all.log", "a", buffering=1)
for i, (m, a, t, r) in enumerate(jobs):
    cmd = [PY, "-I", str(HERE / "agent_run.py"), "--taskset", "tasks_h", "--task", t, "--arm", a, "--model", m,
           "--rep", str(r), "--out", str(out), "--max-cost", "5.0"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    last = (p.stdout.strip().splitlines() or ["(no output)"])[-1]
    log.write(f"{m} {a} {t} r{r} exit={p.returncode} {last}\n")
    if p.returncode != 0:
        log.write(p.stderr[-2000:] + "\n")
    print(i + 1, "/", len(jobs), last, flush=True)
print("all done", flush=True)

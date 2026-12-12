"""Run the pre-registered Exp 5 design in a fixed random order with N parallel workers. Usage: run_all.py <out_dir> [workers]"""
import concurrent.futures as cf, itertools, os, pathlib, random, subprocess, sys

HERE = pathlib.Path(__file__).parent
PY = r"C:\Users\lyuho\Downloads\g4spec-paper\.venv-harness\Scripts\python.exe"
MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
ARMS = ["raw", "g4spec"]
TASKS = ["fe_sampling", "si_mpv", "pb_no_interaction", "nai_in_can", "pbwo4_central", "tile_in_foil"]
REPS = range(5)

out = sys.argv[1]; workers = int(sys.argv[2]) if len(sys.argv) > 2 else 2
jobs = list(itertools.product(MODELS, ARMS, TASKS, REPS))
random.Random(20261209).shuffle(jobs)
log = open(pathlib.Path(out) / "run_all.log", "a", buffering=1)


def run(job):
    m, a, t, r = job
    cmd = [PY, "-I", str(HERE / "agent_run.py"), "--task", t, "--arm", a, "--model", m, "--rep", str(r), "--out", out,
           "--max-cost", "5.0"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    last = (p.stdout.strip().splitlines() or ["(no output)"])[-1]
    log.write(f"{m} {a} {t} r{r} exit={p.returncode} {last}\n")
    if p.returncode != 0:
        log.write(p.stderr[-2000:] + "\n")
    return last


pathlib.Path(out).mkdir(parents=True, exist_ok=True)
with cf.ThreadPoolExecutor(workers) as ex:
    for i, res in enumerate(ex.map(run, jobs)):
        print(i + 1, "/", len(jobs), res, flush=True)
print("all done", flush=True)

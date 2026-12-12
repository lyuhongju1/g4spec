"""Run the pre-registered Exp 9 Claude block. Workers share one queue in a fixed random order; a job is claimed by
creating its run directory under a lock (as in Exp 8). New jobs stop being claimed once the metered spend in the
output directory reaches the budget, so the block never passes it by more than the runs in flight.

Usage: run_all_e.py <out_dir> <n_workers> <budget_usd>
"""
import itertools, json, pathlib, random, subprocess, sys, threading

HERE = pathlib.Path(__file__).parent
PY = r"C:\Users\lyuho\Downloads\g4spec-paper\.venv-harness\Scripts\python.exe"
sys.path.insert(0, str(HERE))
from tasks_e import TASKS  # noqa: E402

MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
ARMS = ["raw", "g4spec"]
REPS = range(3)
out, n, budget = pathlib.Path(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
jobs = list(itertools.product(MODELS, ARMS, sorted(TASKS), REPS))
random.Random(20261213).shuffle(jobs)
rd = lambda j: out / f"{j[0]}__{j[1]}__{j[2]}__r{j[3]}"  # noqa: E731
lock = threading.Lock(); log = open(out / "run_all_e.log", "a", buffering=1)


def spent() -> float:
    s = 0.0
    for f in out.glob("*/result.json"):
        try:
            s += json.loads(f.read_text(encoding="utf-8"))["cost"]
        except Exception:
            pass
    return s


def take():
    with lock:
        if spent() >= budget:
            return None
        for j in jobs:
            if not rd(j).exists():
                (rd(j) / "work").mkdir(parents=True); return j


def worker(k):
    while (j := take()) is not None:
        m, a, t, r = j
        p = subprocess.run([PY, "-I", str(HERE / "agent_run_e.py"), "--task", t, "--arm", a, "--model", m, "--rep", str(r),
                            "--out", str(out), "--max-cost", "5.0"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        log.write(f"w{k} {m} {a} {t} r{r} exit={p.returncode} {(p.stdout.strip().splitlines() or ['(no output)'])[-1]}\n")
        if p.returncode:
            log.write(p.stderr[-2000:] + "\n")


ths = [threading.Thread(target=worker, args=(k,)) for k in range(n)]
[t.start() for t in ths]; [t.join() for t in ths]
done = len(list(out.glob("*/result.json")))
log.write(f"stopped: {done}/{len(jobs)} runs, spent ${spent():.2f}\n"); print("stopped", done, len(jobs), flush=True)

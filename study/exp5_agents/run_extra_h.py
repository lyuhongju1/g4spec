"""Extra workers for Exp 6: take jobs from the END of the same pre-registered order, never one that has started.

The main orchestrator (run_all_h.py) walks the list forwards and only skips finished runs, so an extra worker
must never be inside a job when the main worker reaches it. Each extra worker therefore (1) skips any job whose run
directory already exists, and (2) stops once 10 or fewer unstarted jobs remain, leaving the meeting point to the
main worker. Usage: run_extra_h.py <out_dir> <n_workers>
"""
import itertools, pathlib, random, subprocess, sys, threading

HERE = pathlib.Path(__file__).parent
PY = r"C:\Users\lyuho\Downloads\g4spec-paper\.venv-harness\Scripts\python.exe"
MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
ARMS = ["raw", "g4spec"]
TASKS = ["calo_stochastic", "pbwo4_depth95", "nai_walls", "tilted_tile", "shield_ratio", "stack_overlap", "crossed_pipes"]
REPS = range(4)
MARGIN = 10

out = pathlib.Path(sys.argv[1]); n_workers = int(sys.argv[2])
jobs = list(itertools.product(MODELS, ARMS, TASKS, REPS))
random.Random(20261210).shuffle(jobs)          # identical order to run_all_h.py
run_dir = lambda j: out / f"{j[0]}__{j[1]}__{j[2]}__r{j[3]}"  # noqa: E731
lock = threading.Lock()
log = open(out / "run_extra.log", "a", buffering=1)


def take():
    with lock:
        unstarted = [j for j in jobs if not run_dir(j).exists()]
        if len(unstarted) <= MARGIN:
            return None
        j = unstarted[-1]
        (run_dir(j) / "work").mkdir(parents=True, exist_ok=True)   # claim it before releasing the lock
        return j


def worker(k):
    while (j := take()) is not None:
        m, a, t, r = j
        cmd = [PY, "-I", str(HERE / "agent_run.py"), "--taskset", "tasks_h", "--task", t, "--arm", a, "--model", m,
               "--rep", str(r), "--out", str(out), "--max-cost", "5.0"]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        last = (p.stdout.strip().splitlines() or ["(no output)"])[-1]
        log.write(f"extra{k} {m} {a} {t} r{r} exit={p.returncode} {last}\n")
        if p.returncode != 0:
            log.write(p.stderr[-2000:] + "\n")
    log.write(f"extra{k} stopping: {MARGIN} or fewer unstarted jobs left for the main worker\n")


threads = [threading.Thread(target=worker, args=(k,)) for k in range(n_workers)]
for th in threads: th.start()
for th in threads: th.join()
print("extra workers done", flush=True)

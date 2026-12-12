"""Finish Exp 6: run every job of the pre-registered order that has no run directory yet, with N threads sharing
one queue (claim = create the run directory under a lock). Usage: finish_h.py <out_dir> <n_workers>"""
import itertools, pathlib, random, subprocess, sys, threading
HERE = pathlib.Path(__file__).parent
PY = r"C:\Users\lyuho\Downloads\g4spec-paper\.venv-harness\Scripts\python.exe"
MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
ARMS = ["raw", "g4spec"]
TASKS = ["calo_stochastic", "pbwo4_depth95", "nai_walls", "tilted_tile", "shield_ratio", "stack_overlap", "crossed_pipes"]
out = pathlib.Path(sys.argv[1]); n = int(sys.argv[2])
jobs = list(itertools.product(MODELS, ARMS, TASKS, range(4))); random.Random(20261210).shuffle(jobs)
rd = lambda j: out / f"{j[0]}__{j[1]}__{j[2]}__r{j[3]}"  # noqa: E731
lock = threading.Lock(); log = open(out / "finish.log", "a", buffering=1)
def take():
    with lock:
        for j in jobs:
            if not rd(j).exists():
                (rd(j) / "work").mkdir(parents=True); return j
def worker(k):
    while (j := take()) is not None:
        m, a, t, r = j
        p = subprocess.run([PY, "-I", str(HERE / "agent_run.py"), "--taskset", "tasks_h", "--task", t, "--arm", a, "--model", m,
                            "--rep", str(r), "--out", str(out), "--max-cost", "5.0"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        log.write(f"finish{k} {m} {a} {t} r{r} exit={p.returncode} {(p.stdout.strip().splitlines() or ['(no output)'])[-1]}\n")
        if p.returncode: log.write(p.stderr[-2000:] + "\n")
ths = [threading.Thread(target=worker, args=(k,)) for k in range(n)]
[t.start() for t in ths]; [t.join() for t in ths]
log.write("finish done\n"); print("finish done", flush=True)

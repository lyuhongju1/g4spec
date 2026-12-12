"""Run the pre-registered Exp 8 design. Two threads share one queue (claim = create the run directory under a lock).
Usage: run_all_oa.py <out_dir_partA> <out_dir_partB> <n_workers>"""
import itertools, pathlib, random, subprocess, sys, threading

HERE = pathlib.Path(__file__).parent
PY = r"C:\Users\lyuho\Downloads\g4spec-paper\.venv-harness\Scripts\python.exe"
MODEL, PROVIDER = "qwen/qwen3.6-27b", "DeepInfra"
A = [("tasks", t, arm, r) for t in ["fe_sampling", "si_mpv", "pb_no_interaction", "nai_in_can", "pbwo4_central", "tile_in_foil"]
     for arm in ["raw", "g4spec"] for r in range(5)]
B = [("tasks_h", t, arm, r) for t in ["calo_stochastic", "pbwo4_depth95", "nai_walls", "tilted_tile", "shield_ratio",
                                      "stack_overlap", "crossed_pipes"] for arm in ["raw", "g4spec"] for r in range(4)]
outA, outB, n = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), int(sys.argv[3])
for o in (outA, outB): o.mkdir(parents=True, exist_ok=True)
jobs = A + B
random.Random(20261212).shuffle(jobs)
out_of = lambda j: outA if j[0] == "tasks" else outB  # noqa: E731
rd = lambda j: out_of(j) / f"{MODEL.replace('/', '_')}__{j[2]}__{j[1]}__r{j[3]}"  # noqa: E731
lock = threading.Lock(); log = open(outA.parent / "run_all_oa.log", "a", buffering=1)


def take():
    with lock:
        for j in jobs:
            if not rd(j).exists():
                (rd(j) / "work").mkdir(parents=True); return j


def worker(k):
    while (j := take()) is not None:
        ts, t, arm, r = j
        p = subprocess.run([PY, "-I", str(HERE / "agent_run_oa.py"), "--taskset", ts, "--task", t, "--arm", arm, "--model", MODEL,
                            "--provider", PROVIDER, "--rep", str(r), "--out", str(out_of(j)), "--max-cost", "2.0"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        log.write(f"w{k} {ts} {t} {arm} r{r} exit={p.returncode} {(p.stdout.strip().splitlines() or ['(no output)'])[-1]}\n")
        if p.returncode: log.write(p.stderr[-2000:] + "\n")


ths = [threading.Thread(target=worker, args=(k,)) for k in range(n)]
[t.start() for t in ths]; [t.join() for t in ths]
log.write("all done\n"); print("all done", flush=True)

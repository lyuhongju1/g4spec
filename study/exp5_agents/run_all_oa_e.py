"""Run the pre-registered Exp 9 open-weight block through OpenRouter: Qwen 3.6 27B (as in Exp 8) and, by Amendment 1,
gpt-oss-120b, both served by DeepInfra. Same queue and claim scheme as run_all_oa.py, with the spend stop of
run_all_e.py. Jobs run replicate by replicate (all r0 in random order, then r1, then r2), so a spend stop removes
whole replicates evenly across models, arms and tasks.

Usage: run_all_oa_e.py <out_dir> <n_workers> <budget_usd>
"""
import itertools, json, pathlib, random, subprocess, sys, threading

HERE = pathlib.Path(__file__).parent
PY = r"C:\Users\lyuho\Downloads\g4spec-paper\.venv-harness\Scripts\python.exe"
sys.path.insert(0, str(HERE))
from tasks_e import TASKS  # noqa: E402

MODELS = {"qwen/qwen3.6-27b": "DeepInfra", "openai/gpt-oss-120b": "DeepInfra"}  # Amendment 1 added gpt-oss-120b
out, n, budget = pathlib.Path(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
jobs, rng = [], random.Random(20261214)
for r in range(3):
    layer = list(itertools.product(sorted(MODELS), ["raw", "g4spec"], sorted(TASKS), [r])); rng.shuffle(layer); jobs += layer
rd = lambda j: out / f"{j[0].replace('/', '_')}__{j[1]}__{j[2]}__r{j[3]}"  # noqa: E731
lock = threading.Lock(); log = open(out / "run_all_oa_e.log", "a", buffering=1, encoding="utf-8", errors="replace")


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
        p = subprocess.run([PY, "-I", str(HERE / "agent_run_oa_e.py"), "--task", t, "--arm", a, "--model", m,
                            "--provider", MODELS[m], "--rep", str(r), "--out", str(out), "--max-cost", "2.0"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        log.write(f"w{k} {m} {a} {t} r{r} exit={p.returncode} {(p.stdout.strip().splitlines() or ['(no output)'])[-1]}\n")
        if p.returncode:
            log.write(p.stderr[-2000:] + "\n")


ths = [threading.Thread(target=worker, args=(k,)) for k in range(n)]
[t.start() for t in ths]; [t.join() for t in ths]
done = len(list(out.glob("*/result.json")))
log.write(f"stopped: {done}/{len(jobs)} runs, spent ${spent():.2f}\n"); print("stopped", done, len(jobs), flush=True)

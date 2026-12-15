"""Exp 12 copy (PREREGISTRATION_T.md), arm raw_guide2. Run the pre-registered Exp 10 block (PREREGISTRATION_G.md): the raw_guide arm for the two open-weight models of
Exp 9 on the 35 tasks of tasks_e, 3 replicates (210 runs), through OpenRouter on DeepInfra. Same queue, claim scheme and
spend stop as run_all_oa_e.py, plus two safeguards for a shared laptop: each run starts at idle priority, and no new
run is claimed while free physical memory is below MIN_FREE_GB.

Usage: run_all_oa_g.py <out_dir> <n_workers> <budget_usd>
"""
import ctypes, itertools, json, pathlib, random, subprocess, sys, threading, time

HERE = pathlib.Path(__file__).parent
PY = r"C:\Users\lyuho\Downloads\g4spec-paper\.venv-harness\Scripts\python.exe"
sys.path.insert(0, str(HERE.parent / "exp5_agents"))
from tasks_e import TASKS  # noqa: E402

MODELS = {"qwen/qwen3.6-27b": "DeepInfra", "openai/gpt-oss-120b": "DeepInfra"}
ARMS = ["raw_guide2"]
MIN_FREE_GB = 3.0
IDLE = 0x00000040  # IDLE_PRIORITY_CLASS
out, n, budget = pathlib.Path(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
jobs, rng = [], random.Random(20261215)
for r in range(3):
    layer = list(itertools.product(sorted(MODELS), ARMS, sorted(TASKS), [r])); rng.shuffle(layer); jobs += layer
rd = lambda j: out / f"{j[0].replace('/', '_')}__{j[1]}__{j[2]}__r{j[3]}"  # noqa: E731
lock = threading.Lock(); log = open(out / "run_all_oa_g.log", "a", buffering=1, encoding="utf-8", errors="replace")


class MEM(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def free_gb() -> float:
    m = MEM(); m.dwLength = ctypes.sizeof(MEM); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / 2 ** 30


def spent() -> float:
    s = 0.0
    for f in out.glob("*/result.json"):
        try:
            s += json.loads(f.read_text(encoding="utf-8"))["cost"]
        except Exception:
            pass
    return s


def take():
    while free_gb() < MIN_FREE_GB:
        log.write(f"waiting: free memory {free_gb():.1f} GB < {MIN_FREE_GB} GB\n"); time.sleep(60)
    with lock:
        if spent() >= budget:
            return None
        for j in jobs:
            if not rd(j).exists():
                (rd(j) / "work").mkdir(parents=True); return j


def worker(k):
    while (j := take()) is not None:
        m, a, t, r = j
        p = subprocess.run([PY, "-I", str(HERE / "agent_run_oa_t.py"), "--task", t, "--arm", a, "--model", m,
                            "--provider", MODELS[m], "--rep", str(r), "--out", str(out), "--max-cost", "2.0"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=IDLE)
        log.write(f"w{k} {m} {a} {t} r{r} exit={p.returncode} {(p.stdout.strip().splitlines() or ['(no output)'])[-1]}\n")
        if p.returncode:
            log.write(p.stderr[-2000:] + "\n")


ths = [threading.Thread(target=worker, args=(k,)) for k in range(n)]
[t.start() for t in ths]; [t.join() for t in ths]
done = len(list(out.glob("*/result.json")))
log.write(f"stopped: {done}/{len(jobs)} runs, spent ${spent():.2f}\n"); print("stopped", done, len(jobs), flush=True)

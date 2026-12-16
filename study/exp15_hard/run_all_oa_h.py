"""Exp 15 runner (PREREGISTRATION_H.md): run_all_oa_t.py with the four arms on tasks_hard. Same queue, claim scheme,
idle priority and memory guard. The spend stop counts every result.json under exp15_hard (pilot and main) and stops
claiming new runs at STOP_USD, so that with N workers and a per-run cap of PER_RUN_USD the study cannot pass 0.

Usage: run_all_oa_h.py <out_dir> <n_workers> <pilot|main>
"""
"""Exp 12 copy (PREREGISTRATION_T.md), arm raw_guide2. Run the pre-registered Exp 10 block (PREREGISTRATION_G.md): the raw_guide arm for the two open-weight models of
Exp 9 on the 35 tasks of tasks_e, 3 replicates (210 runs), through OpenRouter on DeepInfra. Same queue, claim scheme and
spend stop as run_all_oa_e.py, plus two safeguards for a shared laptop: each run starts at idle priority, and no new
run is claimed while free physical memory is below MIN_FREE_GB.

Usage: run_all_oa_g.py <out_dir> <n_workers> <budget_usd>
"""
import ctypes, itertools, json, pathlib, random, subprocess, sys, threading, time

HERE = pathlib.Path(__file__).parent
PY = r"C:\Users\lyuho\Downloads\g4spec-paper\.venv-harness\Scripts\python.exe"
sys.path.insert(0, str(HERE))
from tasks_hard import TASKS  # noqa: E402

MODELS = {"qwen/qwen3.6-27b": "DeepInfra", "openai/gpt-oss-120b": "DeepInfra"}
ARMS = ["raw", "raw_guide2", "g4spec", "g4spec_nocheck"]
PILOT_TASKS = ["h2_hpge_well", "h5_sampling_modules", "h7_tilted_sensors", "h11_collimator"]
PER_RUN_USD, CAP_USD = 1.0, 60.0
MIN_FREE_GB = 3.0
IDLE = 0x00000040  # IDLE_PRIORITY_CLASS
out, n, phase = pathlib.Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
budget = CAP_USD - n * PER_RUN_USD - 1.0  # STOP_USD
out.mkdir(parents=True, exist_ok=True)
jobs, rng = [], random.Random(20261216)
if phase == "pilot":
    jobs = list(itertools.product(sorted(MODELS), ARMS, PILOT_TASKS, [9])); rng.shuffle(jobs)
else:
    for r in range(3):
        layer = list(itertools.product(sorted(MODELS), ARMS, sorted(TASKS), [r])); rng.shuffle(layer); jobs += layer
rd = lambda j: out / f"{j[0].replace('/', '_')}__{j[1]}__{j[2]}__r{j[3]}"  # noqa: E731
lock = threading.Lock(); log = open(out / "run_all_oa_h.log", "a", buffering=1, encoding="utf-8", errors="replace")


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
    for f in HERE.glob("main*/*/result.json"):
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
        p = subprocess.run([PY, "-I", str(HERE / "agent_run_oa_h.py"), "--task", t, "--arm", a, "--model", m,
                            "--provider", MODELS[m], "--rep", str(r), "--out", str(out), "--max-cost", str(PER_RUN_USD)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=IDLE)
        log.write(f"w{k} {m} {a} {t} r{r} exit={p.returncode} {(p.stdout.strip().splitlines() or ['(no output)'])[-1]}\n")
        if p.returncode:
            log.write(p.stderr[-2000:] + "\n")


ths = [threading.Thread(target=worker, args=(k,)) for k in range(n)]
[t.start() for t in ths]; [t.join() for t in ths]
# Amendment 2: a run that ended on an infrastructure failure (API error, empty response) is repeated once. The first
# attempt is moved to <out_dir>_infra1/ (still counted by spent()) and its slot is run again.
infra = out.parent / (out.name + "_infra1"); again = []
for j in jobs:
    f = rd(j) / "result.json"
    if f.exists() and json.loads(f.read_text(encoding="utf-8")).get("stop", "").startswith(("api_error", "empty_response")):
        infra.mkdir(exist_ok=True); rd(j).rename(infra / rd(j).name); again.append(j)
if again:
    log.write(f"repeating {len(again)} infrastructure failures once\n")
    all_jobs, jobs = jobs, again
    ths = [threading.Thread(target=worker, args=(k,)) for k in range(min(n, len(again)))]
    [t.start() for t in ths]; [t.join() for t in ths]
    jobs = all_jobs
done = len(list(out.glob("*/result.json")))
log.write(f"stopped: {done}/{len(jobs)} runs, spent ${spent():.2f}\n"); print("stopped", done, len(jobs), flush=True)

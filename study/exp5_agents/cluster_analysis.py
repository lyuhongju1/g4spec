"""Post-hoc robustness check (not pre-registered): accuracy comparisons with runs clustered by task.

Runs on the same task share a prompt and a reference, so they are not independent. For each experiment this script
1. computes the difference in correct rate (g4spec minus raw) and a 95% cluster-bootstrap interval that resamples
   whole tasks with replacement (all models and replicates of a task stay together), and
2. tests the per-task differences with an exact Wilcoxon signed-rank test (task = unit of analysis), plus a sign test.
A mixed-effects logistic model with a random task intercept is not used: the Exp 8 data are quasi-separated
(g4spec correct in nearly every run), so its arm coefficient is not identified, as for the registered logit.

Usage: cluster_analysis.py   (run from exp5_agents with .venv-ana, python -I)
Output: cluster_analysis.txt
"""
import json, pathlib, sys
import numpy as np
from scipy.stats import wilcoxon, binomtest

HERE = pathlib.Path(__file__).resolve().parent
EXPS = [("Exp 5 (well-specified, 3 Claude models)", ["main"]),
        ("Exp 6 (realistic and impossible, 3 Claude models)", ["main_h"]),
        ("Exp 8 (open-weight model, all 13 tasks)", ["main_oa/partA", "main_oa/partB"])]
B = 20000
rng = np.random.default_rng(20261211)


def load(dirs):
    rows = []
    for d in dirs:
        for r in json.load(open(HERE / d / "graded.json", encoding="utf-8")):
            rows.append((r["task"], r["arm"], r["verdict"] == "correct"))
    return rows


def per_task(rows):
    t = {}
    for task, arm, ok in rows:
        c = t.setdefault(task, {"raw": [0, 0], "g4spec": [0, 0]})
        c[arm][0] += ok; c[arm][1] += 1
    return t


out = []
for name, dirs in EXPS:
    T = per_task(load(dirs)); tasks = sorted(T)
    k_raw = np.array([T[x]["raw"][0] for x in tasks]); n_raw = np.array([T[x]["raw"][1] for x in tasks])
    k_g4 = np.array([T[x]["g4spec"][0] for x in tasks]); n_g4 = np.array([T[x]["g4spec"][1] for x in tasks])
    diff = k_g4.sum() / n_g4.sum() - k_raw.sum() / n_raw.sum()
    idx = rng.integers(0, len(tasks), size=(B, len(tasks)))
    bd = k_g4[idx].sum(1) / n_g4[idx].sum(1) - k_raw[idx].sum(1) / n_raw[idx].sum(1)
    lo, hi = np.percentile(bd, [2.5, 97.5])
    d_task = k_g4 / n_g4 - k_raw / n_raw
    nz = d_task[d_task != 0]
    if len(nz):
        w = wilcoxon(nz, alternative="two-sided", method="exact")
        s = binomtest(int((nz > 0).sum()), len(nz), 0.5)
        tests = (f"Wilcoxon signed-rank over {len(nz)} tasks with a nonzero difference: p = {w.pvalue:.2g}; "
                 f"sign test {int((nz > 0).sum())}/{len(nz)} favor g4spec, p = {s.pvalue:.2g}")
    else:
        tests = "no task shows any difference between arms; no test possible"
    out += [f"== {name}",
            f"  runs: raw {n_raw.sum()}, g4spec {n_g4.sum()}; tasks {len(tasks)}",
            f"  correct rate: raw {k_raw.sum()}/{n_raw.sum()}, g4spec {k_g4.sum()}/{n_g4.sum()}",
            f"  difference g4spec - raw = {diff:+.3f}, task-cluster bootstrap 95% CI [{lo:+.3f}, {hi:+.3f}] (B = {B})",
            f"  {tests}",
            "  per task (raw / g4spec): " + ", ".join(f"{x} {k_raw[i]}/{n_raw[i]} vs {k_g4[i]}/{n_g4[i]}"
                                                        for i, x in enumerate(tasks)), ""]

# Exp 8 on valid tasks only (impossible-setup refusals need no Geant4)
rows = [r for r in load(["main_oa/partA", "main_oa/partB"]) if r[0] not in ("stack_overlap", "crossed_pipes")]
T = per_task(rows); tasks = sorted(T)
k_raw = np.array([T[x]["raw"][0] for x in tasks]); n_raw = np.array([T[x]["raw"][1] for x in tasks])
k_g4 = np.array([T[x]["g4spec"][0] for x in tasks]); n_g4 = np.array([T[x]["g4spec"][1] for x in tasks])
idx = rng.integers(0, len(tasks), size=(B, len(tasks)))
bd = k_g4[idx].sum(1) / n_g4[idx].sum(1) - k_raw[idx].sum(1) / n_raw[idx].sum(1)
lo, hi = np.percentile(bd, [2.5, 97.5]); d_task = k_g4 / n_g4 - k_raw / n_raw; nz = d_task[d_task != 0]
w = wilcoxon(nz, method="exact")
out += ["== Exp 8, 11 valid tasks only",
        f"  correct rate: raw {k_raw.sum()}/{n_raw.sum()}, g4spec {k_g4.sum()}/{n_g4.sum()}",
        f"  difference {k_g4.sum()/n_g4.sum()-k_raw.sum()/n_raw.sum():+.3f}, cluster bootstrap 95% CI [{lo:+.3f}, {hi:+.3f}]",
        f"  Wilcoxon over {len(nz)} tasks: p = {w.pvalue:.2g}; g4spec better on {(nz>0).sum()} of {len(nz)}", ""]

text = "\n".join(out)
(HERE / "cluster_analysis.txt").write_text(text, encoding="utf-8", newline="\n")
sys.stdout.reconfigure(encoding="utf-8"); print(text)

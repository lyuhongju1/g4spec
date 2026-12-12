"""Exp 5 analysis as pre-registered (PREREGISTRATION.md). Usage: analyze_prereg.py main/graded.json"""
import collections, json, math, sys
import numpy as np
from scipy import stats

rows = json.load(open(sys.argv[1]))
INFRA = {"claude-sonnet-5-5__g4spec__fe_sampling__r3"}  # every command failed 0xC0000142 (orchestrator lost console)

def wilson(k, n, z=1.96):
    if n == 0: return (float("nan"),) * 2
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)

def acc(sub, label):
    out = {}
    for arm in ("raw", "g4spec"):
        r = [x for x in sub if x["arm"] == arm]; k = sum(x["verdict"] == "correct" for x in r)
        out[arm] = (k, len(r))
    (k1, n1), (k2, n2) = out["raw"], out["g4spec"]
    p = stats.fisher_exact([[k1, n1 - k1], [k2, n2 - k2]])[1]
    lo1, hi1 = wilson(k1, n1); lo2, hi2 = wilson(k2, n2)
    print(f"  {label:28s} raw {k1}/{n1} [{lo1:.3f},{hi1:.3f}]   g4spec {k2}/{n2} [{lo2:.3f},{hi2:.3f}]   Fisher p={p:.3f}")

print("1. PRIMARY: correct rate (as registered: infrastructure failure counted as no_answer)")
acc(rows, "pooled")
for m in sorted({x["model"] for x in rows}): acc([x for x in rows if x["model"] == m], m)
print("   sensitivity, infrastructure-failed run excluded:")
acc([x for x in rows if x["run"] not in INFRA], "pooled (excl. infra)")

print("\n2. Logistic regression correct ~ arm + model + task: not estimable; 179/180 outcomes are 1 (no variation to model).")

print("\n3. Confidently wrong (answer outside tolerance):")
for arm in ("raw", "g4spec"):
    print(f"  {arm}: {sum(x['verdict'] == 'wrong' for x in rows if x['arm'] == arm)}/{sum(x['arm'] == arm for x in rows)}")

print("\n4. Process outcomes, median [IQR] per arm, Mann-Whitney U two-sided (infrastructure-failed run excluded):")
clean = [x for x in rows if x["run"] not in INFRA]
for metric in ("cost", "turns", "failed_cmds", "n_cmds", "seconds"):
    print(f"  {metric}")
    for m in ["pooled"] + sorted({x["model"] for x in clean}):
        sub = clean if m == "pooled" else [x for x in clean if x["model"] == m]
        a = np.array([x[metric] for x in sub if x["arm"] == "raw"], float); b = np.array([x[metric] for x in sub if x["arm"] == "g4spec"], float)
        u = stats.mannwhitneyu(a, b, alternative="two-sided")
        q = lambda v: f"{np.median(v):.3g} [{np.percentile(v, 25):.3g}-{np.percentile(v, 75):.3g}]"  # noqa: E731
        print(f"    {m:18s} raw {q(a):22s} g4spec {q(b):22s} ratio(med) {np.median(b) / np.median(a) if np.median(a) else float('nan'):.2f}  p={u.pvalue:.2g}")

print("\n5. Descriptive")
print("  per-task correct (raw / g4spec):")
for t in sorted({x["task"] for x in rows}):
    s = [x for x in rows if x["task"] == t]
    print(f"    {t:18s} {sum(x['verdict'] == 'correct' for x in s if x['arm'] == 'raw')}/{sum(x['arm'] == 'raw' for x in s)}"
          f"  {sum(x['verdict'] == 'correct' for x in s if x['arm'] == 'g4spec')}/{sum(x['arm'] == 'g4spec' for x in s)}"
          f"   median |err| raw {np.median([abs(x['rel_err']) for x in s if x['arm'] == 'raw' and x['rel_err'] is not None]) * 100:.2f}%"
          f" g4spec {np.median([abs(x['rel_err']) for x in s if x['arm'] == 'g4spec' and x['rel_err'] is not None]) * 100:.2f}%")
g = [x for x in clean if x["arm"] == "g4spec"]
print(f"  g4spec arm: used g4spec in {sum(x['used_g4spec'] for x in g)}/{len(g)} runs; wrote raw geant4_pybind code in {sum(x['used_pybind'] for x in g)}/{len(g)}")
print(f"  total cost ${sum(x['cost'] for x in rows):.2f}")

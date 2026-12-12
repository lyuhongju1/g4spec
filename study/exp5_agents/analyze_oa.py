"""Exp 8 analysis as pre-registered (PREREGISTRATION_OA.md).

Usage: analyze_oa.py <partA_dir> <partB_dir>
Each dir must already hold graded.json (grade.py for Part A, grade_h.py for Part B).
Infrastructure failures (any command that could not start, exit 0xC0000142, or a run stopped by an API error)
are counted as registered and also reported excluded.
"""
import collections, json, math, pathlib, sys
import numpy as np
from scipy import optimize, stats

LAUNCH_FAIL = 3221225794  # 0xC0000142


def load(d):
    d = pathlib.Path(d)
    rows = json.load(open(d / "graded.json"))
    for r in rows:
        res = json.loads((d / r["run"] / "result.json").read_text(encoding="utf-8"))
        cmds = [tc for t in res["turns"] for tc in t.get("tool_calls", [])]
        r["infra"] = any(c.get("exit") == LAUNCH_FAIL for c in cmds) or str(res["stop"]).startswith(("api_error", "error"))
        r["part"] = d.name
    return rows


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 2
    p = k / n; dd = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / dd, (c + h) / dd)


def acc(sub, label):
    k = {a: sum(x["verdict"] == "correct" for x in sub if x["arm"] == a) for a in ("raw", "g4spec")}
    n = {a: sum(x["arm"] == a for x in sub) for a in ("raw", "g4spec")}
    p = stats.fisher_exact([[k["raw"], n["raw"] - k["raw"]], [k["g4spec"], n["g4spec"] - k["g4spec"]]])[1]
    (l1, h1), (l2, h2) = wilson(k["raw"], n["raw"]), wilson(k["g4spec"], n["g4spec"])
    print(f"  {label:26s} raw {k['raw']}/{n['raw']} [{l1:.3f},{h1:.3f}]   g4spec {k['g4spec']}/{n['g4spec']} "
          f"[{l2:.3f},{h2:.3f}]   Fisher p={p:.2g}")


def logit(sub):
    """correct ~ arm + task (one model). Plain maximum likelihood; flags (quasi-)separation."""
    tasks = sorted({x["task"] for x in sub})
    X = np.array([[1.0, x["arm"] == "g4spec"] + [x["task"] == t for t in tasks[1:]] for x in sub], float)
    y = np.array([x["verdict"] == "correct" for x in sub], float)
    nll = lambda b: np.sum(np.logaddexp(0, X @ b) - y * (X @ b))  # noqa: E731
    fit = optimize.minimize(nll, np.zeros(X.shape[1]), method="BFGS")
    pr = 1 / (1 + np.exp(-(X @ fit.x)))
    sep = bool(np.any((pr < 1e-6) | (pr > 1 - 1e-6)) or np.any(np.abs(fit.x) > 15))
    try:
        w = pr * (1 - pr); se = np.sqrt(np.diag(np.linalg.inv(X.T @ (X * w[:, None]))))
    except np.linalg.LinAlgError:
        se = np.full(X.shape[1], np.nan)
    return fit.x[1], se[1], sep


parts = [load(a) for a in sys.argv[1:3]]
rows = parts[0] + parts[1]
clean = [x for x in rows if not x["infra"]]
print(f"runs: Part A {len(parts[0])}, Part B {len(parts[1])}; infrastructure failures {sum(x['infra'] for x in rows)}: "
      f"{[x['run'] for x in rows if x['infra']]}")
print("stop reasons:", dict(collections.Counter((x["arm"], x["stop"]) for x in rows)))

print("\n1. PRIMARY: correct rate per arm (as registered; infrastructure failures counted as not correct)")
for label, sub in (("Part A", parts[0]), ("Part B", parts[1]), ("pooled", rows)):
    acc(sub, label)
print("   sensitivity, infrastructure failures excluded:")
for label, sub in (("Part A", parts[0]), ("Part B", parts[1]), ("pooled", rows)):
    acc([x for x in sub if not x["infra"]], label + " (excl. infra)")

print("\n2. Logistic regression correct ~ arm + task (single model), log-odds of g4spec vs raw:")
for label, sub in (("Part A", parts[0]), ("Part B", parts[1])):
    b, se, sep = logit(sub)
    print(f"  {label}: beta_arm = {b:.2f} +- {se:.2f}" + ("   (quasi-separation: estimate unreliable, rely on Fisher)" if sep else ""))

print("\n3. Secondary outcomes per arm")
for v in ("wrong", "no_answer", "silent_build", "false_alarm"):
    print(f"  {v:13s} " + "   ".join(
        f"{a} {sum(x['verdict'] == v for x in rows if x['arm'] == a)}/{sum(x['arm'] == a for x in rows)}" for a in ("raw", "g4spec")))
print("  no_answer by stop reason:", dict(collections.Counter((x["arm"], x["stop"]) for x in rows if x["verdict"] == "no_answer")))

print("\n4. Process, median [IQR] per arm, Mann-Whitney U two-sided (infrastructure failures excluded)")
for metric in ("cost", "turns", "n_cmds", "failed_cmds", "seconds"):
    a = np.array([x[metric] for x in clean if x["arm"] == "raw"], float)
    b = np.array([x[metric] for x in clean if x["arm"] == "g4spec"], float)
    q = lambda v: f"{np.median(v):.3g} [{np.percentile(v, 25):.3g}-{np.percentile(v, 75):.3g}]"  # noqa: E731
    p = stats.mannwhitneyu(a, b, alternative="two-sided").pvalue
    r = np.median(b) / np.median(a) if np.median(a) else float("nan")
    print(f"  {metric:12s} raw {q(a):24s} g4spec {q(b):24s} ratio(med) {r:.2f}  p={p:.2g}")

print("\n5. Descriptive, per task (correct raw / g4spec)")
for t in sorted({x["task"] for x in rows}):
    s = [x for x in rows if x["task"] == t]
    cell = lambda a: f"{sum(x['verdict'] == 'correct' for x in s if x['arm'] == a)}/{sum(x['arm'] == a for x in s)}"  # noqa: E731
    v = {a: dict(collections.Counter(x["verdict"] for x in s if x["arm"] == a)) for a in ("raw", "g4spec")}
    print(f"  {t:18s} {cell('raw'):6s} {cell('g4spec'):6s}  raw {v['raw']}  g4spec {v['g4spec']}")
g = [x for x in clean if x["arm"] == "g4spec"]
print(f"  g4spec arm: used g4spec in {sum(x['used_g4spec'] for x in g)}/{len(g)}; wrote geant4_pybind code in {sum(x['used_pybind'] for x in g)}/{len(g)}")
print(f"  total cost ${sum(x['cost'] for x in rows):.2f}")

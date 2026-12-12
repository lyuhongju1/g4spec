"""Pre-registered Exp 9 analysis (PREREGISTRATION_E.md). Usage: analyze_e.py <graded_e.json> <out.txt>

Primary: correct rate per arm on the 32 tasks of families F1-F5, all runs of the block pooled over models;
  (a) two-sided Fisher exact test on runs, with 95% Wilson intervals;
  (b) task as the unit: task-cluster bootstrap 95% interval for the difference (B = 20000, seed 20261213) and an exact
      Wilcoxon signed-rank test on per-task differences (tasks with no difference dropped), plus a sign test.
Secondary (each reported, not corrected for multiplicity; see the pre-registration):
  S1 correct rate per model; S2 per family F1-F5; S3 family F6 (setups g4spec cannot express) per arm, with how the
  g4spec-arm agents solved it (g4spec only, geant4-pybind, both); S4 wrong / false_alarm / no_answer rates;
  S5 process outcomes (cost, turns, failed commands, wall time): medians and IQR per arm per model, Mann-Whitney U;
  S6 g4spec arm runs that used geant4-pybind, and raw arm runs that used g4spec (should be none).
"""
import json, pathlib, sys
import numpy as np
from scipy.stats import fisher_exact, mannwhitneyu, wilcoxon, binomtest

rows = json.load(open(sys.argv[1], encoding="utf-8")); out = []
P = lambda *a: out.append(" ".join(str(x) for x in a))  # noqa: E731
B = 20000; rng = np.random.default_rng(20261213)


def proportion_confint(k, n, method="wilson", z=1.959963984540054):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def rate(rs):
    k = sum(r["verdict"] == "correct" for r in rs); n = len(rs)
    lo, hi = proportion_confint(k, n, method="wilson") if n else (float("nan"),) * 2
    return k, n, f"{k}/{n} ({100 * k / max(n, 1):.1f}%, Wilson {100 * lo:.0f}-{100 * hi:.0f}%)"


def compare(rs, label):
    a = [r for r in rs if r["arm"] == "raw"]; b = [r for r in rs if r["arm"] == "g4spec"]
    ka, na, sa = rate(a); kb, nb, sb = rate(b)
    p = fisher_exact([[ka, na - ka], [kb, nb - kb]])[1] if na and nb else float("nan")
    P(f"  {label}: raw {sa} | g4spec {sb} | Fisher p = {p:.3g}")


def cluster(rs, label):
    T = {}
    for r in rs:
        c = T.setdefault(r["task"], {"raw": [0, 0], "g4spec": [0, 0]}); c[r["arm"]][0] += r["verdict"] == "correct"; c[r["arm"]][1] += 1
    tasks = [t for t in sorted(T) if T[t]["raw"][1] and T[t]["g4spec"][1]]
    kr = np.array([T[t]["raw"][0] for t in tasks]); nr = np.array([T[t]["raw"][1] for t in tasks])
    kg = np.array([T[t]["g4spec"][0] for t in tasks]); ng = np.array([T[t]["g4spec"][1] for t in tasks])
    d = kg.sum() / ng.sum() - kr.sum() / nr.sum()
    idx = rng.integers(0, len(tasks), size=(B, len(tasks)))
    bd = kg[idx].sum(1) / ng[idx].sum(1) - kr[idx].sum(1) / nr[idx].sum(1); lo, hi = np.percentile(bd, [2.5, 97.5])
    dt = kg / ng - kr / nr; nz = dt[dt != 0]
    if len(nz):
        w = wilcoxon(nz, method="exact" if len(nz) <= 50 else "auto"); s = binomtest(int((nz > 0).sum()), len(nz))
        tests = f"Wilcoxon over {len(nz)} tasks with a difference p = {w.pvalue:.3g}; sign test {(nz > 0).sum()}/{len(nz)} favor g4spec, p = {s.pvalue:.3g}"
    else:
        tests = "no task differs between arms"
    P(f"  {label}: difference g4spec - raw {d:+.3f}, task-cluster bootstrap 95% CI [{lo:+.3f}, {hi:+.3f}]; {tests}")
    P("    per task (raw / g4spec): " + ", ".join(f"{t} {kr[i]}/{nr[i]} vs {kg[i]}/{ng[i]}" for i, t in enumerate(tasks)))


main = [r for r in rows if r["family"] != "F6"]; f6 = [r for r in rows if r["family"] == "F6"]
P("== Exp 9 pre-registered analysis"); P(f"runs: {len(rows)} (F1-F5 {len(main)}, F6 {len(f6)})")
P("Primary (F1-F5, all models pooled)"); compare(main, "correct"); cluster(main, "task as unit")
P("S1 per model")
for m in sorted({r["model"] for r in main}):
    compare([r for r in main if r["model"] == m], m)
P("S2 per family")
for f in sorted({r["family"] for r in main}):
    compare([r for r in main if r["family"] == f], f)
P("S3 family F6 (uniform area source, magnetic field)"); compare(f6, "F6")
for t in sorted({r["task"] for r in f6}):
    compare([r for r in f6 if r["task"] == t], t)
g = [r for r in f6 if r["arm"] == "g4spec"]
P("  g4spec-arm F6 runs by route: " + ", ".join(f"{k} {sum(1 for r in g if (r['used_g4spec'], r['used_pybind']) == v)}"
                                               for k, v in (("g4spec only", (True, False)), ("pybind only", (False, True)),
                                                            ("both", (True, True)), ("neither", (False, False)))))
P("S4 verdicts per arm (F1-F5)")
for arm in ("raw", "g4spec"):
    a = [r for r in main if r["arm"] == arm]
    P(f"  {arm}: " + ", ".join(f"{v} {sum(r['verdict'] == v for r in a)}" for v in ("correct", "wrong", "false_alarm", "no_answer")))
P("S5 process outcomes (F1-F5): median [IQR] raw vs g4spec, Mann-Whitney U")
for m in sorted({r["model"] for r in main}) + ["all"]:
    sub = main if m == "all" else [r for r in main if r["model"] == m]
    for key in ("cost", "turns", "failed_cmds", "seconds"):
        x = np.array([r[key] for r in sub if r["arm"] == "raw"], float); y = np.array([r[key] for r in sub if r["arm"] == "g4spec"], float)
        if len(x) and len(y):
            p = mannwhitneyu(x, y).pvalue
            q = lambda v: f"{np.median(v):.3g} [{np.percentile(v, 25):.3g}-{np.percentile(v, 75):.3g}]"  # noqa: E731
            P(f"  {m:18s} {key:12s} raw {q(x)} | g4spec {q(y)} | p = {p:.3g}")
P("S6 tool use")
P(f"  g4spec arm runs that used geant4-pybind: {sum(r['used_pybind'] for r in rows if r['arm'] == 'g4spec')} of "
  f"{sum(r['arm'] == 'g4spec' for r in rows)} (F1-F5: {sum(r['used_pybind'] for r in main if r['arm'] == 'g4spec')})")
P(f"  raw arm runs that called g4spec: {sum(r['used_g4spec'] for r in rows if r['arm'] == 'raw')}")
P(f"  answers given in a unit other than the one asked for: {sum(r['unit_mismatch'] for r in rows)}")
P(f"total cost ${sum(r['cost'] for r in rows):.2f}")
text = "\n".join(out); pathlib.Path(sys.argv[2]).write_text(text, encoding="utf-8", newline="\n")
sys.stdout.reconfigure(encoding="utf-8"); print(text)

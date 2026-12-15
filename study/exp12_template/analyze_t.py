"""Exp 12 analysis as registered in PREREGISTRATION_T.md. Compares raw_guide2 (graded_e.json from grade_e.py on main_t)
with the recorded Exp 9 g4spec and raw arms and the recorded Exp 10 raw_guide arm, families 1 to 5.
Usage: analyze_t.py"""
import collections, json, pathlib, statistics as st
import numpy as np
from scipy import stats
HERE = pathlib.Path(__file__).parent
g9 = json.load(open(HERE.parent / "exp5_agents" / "main_oa_e" / "graded_e_oa.json"))
gg = json.load(open(HERE.parent / "exp10_guide" / "graded_e.json"))
gt = json.load(open(HERE / "graded_e.json"))
F15 = {"F1", "F2", "F3", "F4", "F5"}; RANGE = {"F1", "F2"}
arms = {"raw": [r for r in g9 if r["arm"] == "raw"], "g4spec": [r for r in g9 if r["arm"] == "g4spec"],
        "raw_guide": gg, "raw_guide2": gt}
ok = lambda r: r["verdict"] == "correct"  # noqa: E731

def counts(rows, fam=F15):
    s = [r for r in rows if r["family"] in fam]; return sum(map(ok, s)), len(s)

def task_rates(rows):
    t = collections.defaultdict(list)
    for r in rows:
        if r["family"] in F15: t[r["task"]].append(ok(r))
    return {k: np.mean(v) for k, v in t.items()}

def compare(a, b):
    ka, na = counts(arms[a]); kb, nb = counts(arms[b])
    p = stats.fisher_exact([[ka, na - ka], [kb, nb - kb]])[1]
    ra, rb = task_rates(arms[a]), task_rates(arms[b]); common = sorted(set(ra) & set(rb))
    d = np.array([ra[t] - rb[t] for t in common]); nz = d[d != 0]
    w = stats.wilcoxon(nz).pvalue if len(nz) else float("nan")
    rng = np.random.default_rng(20261213); boot = [rng.choice(d, len(d)).mean() for _ in range(20000)]
    print(f"{a} {ka}/{na} vs {b} {kb}/{nb}: Fisher p {p:.2g}; tasks {a} ahead {int((d > 0).sum())}, behind "
          f"{int((d < 0).sum())}, tied {int((d == 0).sum())} of {len(d)}; Wilcoxon p {w:.2g}; "
          f"mean per-task difference {d.mean():+.2f} [{np.percentile(boot, 2.5):+.2f}, {np.percentile(boot, 97.5):+.2f}]")

print("runs graded:", {k: len(v) for k, v in arms.items()})
print("== primary (families 1 to 5, both models pooled)")
compare("raw_guide2", "g4spec"); compare("raw_guide2", "raw_guide")
kg2, n2 = counts(arms["raw_guide2"]); kg, ng = counts(arms["g4spec"]); kx, nx = counts(arms["raw_guide"])
print(f"share of the raw_guide-to-g4spec gap closed: ({kg2}/{n2} - {kx}/{nx})/({kg}/{ng} - {kx}/{nx}) = "
      f"{(kg2 / n2 - kx / nx) / (kg / ng - kx / nx):.2f}")
print("== secondary")
for a in arms:
    k, n = counts(arms[a], RANGE); print(f"range families F1-F2 {a}: {k}/{n}")
for a in arms:
    print(a, "per family", {f: "%d/%d" % counts(arms[a], {f}) for f in sorted(F15 | {"F6"})})
for m in ("openai/gpt-oss-120b", "qwen/qwen3.6-27b"):
    line = []
    for a in arms:
        rows = [r for r in arms[a] if r["model"] == m]; k, n = counts(rows); f = [r for r in rows if r["family"] in F15]
        line.append(f"{a} {k}/{n}, median turns {st.median([r['turns'] for r in f]):.0f}, median s "
                    f"{st.median([r['seconds'] for r in f]):.0f}, 50-turn runs {sum(r['turns'] >= 50 for r in f)}, "
                    f"${sum(r['cost'] or 0 for r in rows):.2f}")
    print(m.split("/")[1], "|", " | ".join(line))
for a in arms:
    rows = arms[a]; k, n = counts(rows, {"F6"})
    print(f"family 6 {a}: {k}/{n}; verdicts F1-5 {dict(collections.Counter(r['verdict'] for r in rows if r['family'] in F15))}")
print("== raw_guide2 misses (all families)")
for r in arms["raw_guide2"]:
    if not ok(r): print(f"  {r['run']} {r['verdict']} raw={r['answer_raw']} ref={r['ref']:.4g}")

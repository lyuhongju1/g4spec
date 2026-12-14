"""Exp 10 analysis as registered in PREREGISTRATION_G.md. Compares the raw_guide arm (graded_e.json, from grade_e.py on
main_g) with the recorded Exp 9 raw and g4spec arms (exp5_agents/main_oa_e/graded_e_oa.json), families 1 to 5.
Usage: analyze_g.py"""
import collections, json, pathlib, statistics as st
import numpy as np
from scipy import stats
HERE = pathlib.Path(__file__).parent
g9 = json.load(open(HERE.parent / "exp5_agents" / "main_oa_e" / "graded_e_oa.json"))
gg = json.load(open(HERE / "graded_e.json"))
F15 = {"F1", "F2", "F3", "F4", "F5"}
arms = {"raw": [r for r in g9 if r["arm"] == "raw"], "g4spec": [r for r in g9 if r["arm"] == "g4spec"], "raw_guide": gg}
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
compare("raw_guide", "raw"); compare("g4spec", "raw_guide")
kr, _ = counts(arms["raw"]); kg, _ = counts(arms["g4spec"]); kx, nx = counts(arms["raw_guide"])
print(f"share of the raw-to-g4spec gap closed by the guide: ({kx}/{nx} - raw)/(g4spec - raw) = "
      f"{(kx / nx - kr / 192) / (kg / 192 - kr / 192):.2f}" if nx else "no runs yet")
print("== secondary")
for m in ("openai/gpt-oss-120b", "qwen/qwen3.6-27b"):
    line = []
    for a in ("raw", "raw_guide", "g4spec"):
        rows = [r for r in arms[a] if r["model"] == m]; k, n = counts(rows); f = [r for r in rows if r["family"] in F15]
        line.append(f"{a} {k}/{n}, median turns {st.median([r['turns'] for r in f]) if f else float('nan'):.0f}, "
                    f"50-turn runs {sum(r['turns'] >= 50 for r in f)}, ${sum(r['cost'] or 0 for r in rows):.2f}")
    print(m.split("/")[1], "|", " | ".join(line))
for a in ("raw", "raw_guide", "g4spec"):
    rows = arms[a]; k, n = counts(rows, {"F6"})
    print(f"family 6 {a}: {k}/{n}; verdicts F1-5 {dict(collections.Counter(r['verdict'] for r in rows if r['family'] in F15))}")

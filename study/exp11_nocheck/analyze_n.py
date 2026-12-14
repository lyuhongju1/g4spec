"""Exp 11 analysis as registered in PREREGISTRATION_N.md. Compares the g4spec_nocheck arm (graded_e.json from grade_e.py
on main_n) with the recorded Exp 9 g4spec arm and the Exp 10 raw_guide arm, families 1 to 5, and reports the
re-validation of executed specs (revalidated_n.json from revalidate_n.py). Usage: analyze_n.py"""
import collections, json, pathlib, statistics as st
import numpy as np
from scipy import stats
HERE = pathlib.Path(__file__).parent
g9 = json.load(open(HERE.parent / "exp5_agents" / "main_oa_e" / "graded_e_oa.json"))
arms = {"raw": [r for r in g9 if r["arm"] == "raw"], "g4spec": [r for r in g9 if r["arm"] == "g4spec"],
        "raw_guide": json.load(open(HERE.parent / "exp10_guide" / "graded_e.json")),
        "g4spec_nocheck": json.load(open(HERE / "graded_e.json"))}
F15 = {"F1", "F2", "F3", "F4", "F5"}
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
compare("g4spec", "g4spec_nocheck")
print("== secondary")
compare("g4spec_nocheck", "raw_guide")
kg, _ = counts(arms["g4spec"]); kn, nn = counts(arms["g4spec_nocheck"]); kx, _ = counts(arms["raw_guide"])
if nn and kg != kx:
    print(f"share of the g4spec lead over raw_guide lost without checks: (g4spec - nocheck)/(g4spec - raw_guide) = "
          f"{(kg / 192 - kn / nn) / (kg / 192 - kx / 192):.2f}")
for m in ("openai/gpt-oss-120b", "qwen/qwen3.6-27b"):
    line = []
    for a in ("raw_guide", "g4spec_nocheck", "g4spec"):
        rows = [r for r in arms[a] if r["model"] == m]; k, n = counts(rows); f = [r for r in rows if r["family"] in F15]
        line.append(f"{a} {k}/{n}, median turns {st.median([r['turns'] for r in f]) if f else float('nan'):.0f}, "
                    f"50-turn runs {sum(r['turns'] >= 50 for r in f)}, ${sum(r['cost'] or 0 for r in rows):.2f}")
    print(m.split("/")[1], "|", " | ".join(line))
for a in ("g4spec_nocheck", "g4spec"):
    rows = arms[a]; k, n = counts(rows, {"F6"})
    print(f"family 6 {a}: {k}/{n}; verdicts F1-5 {dict(collections.Counter(r['verdict'] for r in rows if r['family'] in F15))}")
rv_path = HERE / "revalidated_n.json"
if rv_path.exists():
    rv = json.load(open(rv_path)); fam = {r["run"]: r for r in arms["g4spec_nocheck"]}
    sel = {k: v for k, v in rv.items() if k in fam and fam[k]["family"] in F15}
    bad = {k for k, v in sel.items() if any(r["errors"] for r in v)}
    codes = collections.Counter(c for k in bad for r in sel[k] for c in set(r["errors"]))
    ok_bad = sum(ok(fam[k]) for k in bad); ok_clean = sum(ok(fam[k]) for k in set(sel) - bad)
    print(f"executed specs re-validated: {sum(len(v) for v in sel.values())} in {len(sel)} runs; runs that executed at "
          f"least one spec with errors {len(bad)}; correct among them {ok_bad}/{len(bad)}, among the others "
          f"{ok_clean}/{len(sel) - len(bad)}; error codes {dict(codes)}")

"""Exp 2 analysis. Usage: analyze.py <handwritten.npz> <g4spec run_dir> [<second g4spec run_dir> for a g4spec-vs-g4spec control]"""
import json, pathlib, sys
import numpy as np, pandas as pd, pyarrow.parquet as pq
from scipy import stats

def load_g4spec(run_dir):
    d = pathlib.Path(run_dir)
    ev = pq.read_table(d / "events.parquet").to_pandas()
    cells = pq.read_table(d / "cells.parquet").to_pandas()
    n = len(ev); lay = np.zeros((n, 50))
    for e, c, v in zip(cells["event"], cells["copy"], cells["edep_MeV"]): lay[e, c] += v
    return lay

def res68(x):
    med = np.median(x); lo, hi = np.percentile(x, [16, 84]); return (hi - lo) / 2 / med

def compare(a, b, label, rng=np.random.default_rng(1)):
    ta, tb = a.sum(1), b.sum(1)
    t = stats.ttest_ind(ta, tb, equal_var=False)
    ks = stats.ks_2samp(ta, tb)
    boot = [res68(rng.choice(ta, len(ta))) - res68(rng.choice(tb, len(tb))) for _ in range(2000)]
    ma, mb = a.mean(0), b.mean(0); sa, sb = a.std(0, ddof=1) / np.sqrt(len(a)), b.std(0, ddof=1) / np.sqrt(len(b))
    m = (sa ** 2 + sb ** 2) > 0
    chi2 = float((((ma - mb) ** 2)[m] / (sa ** 2 + sb ** 2)[m]).sum()); ndf = int(m.sum())
    out = {"label": label, "n": [len(a), len(b)],
           "mean_MeV": [ta.mean(), tb.mean()], "sem_MeV": [ta.std(ddof=1) / np.sqrt(len(ta)), tb.std(ddof=1) / np.sqrt(len(tb))],
           "welch_p": t.pvalue, "ks_D": ks.statistic, "ks_p": ks.pvalue,
           "res68": [res68(ta), res68(tb)], "res68_diff_95ci": list(np.percentile(boot, [2.5, 97.5])),
           "profile_chi2": chi2, "profile_ndf": ndf, "profile_p": float(stats.chi2.sf(chi2, ndf))}
    print(json.dumps(out, indent=1, default=float)); return out

hw = np.load(sys.argv[1]); a = hw["layers"]
b = load_g4spec(sys.argv[2])
res = [compare(a, b, "handwritten vs g4spec")]
if len(sys.argv) > 3: res.append(compare(b, load_g4spec(sys.argv[3]), "g4spec seed A vs seed B (control)"))
json.dump(res, open(pathlib.Path(sys.argv[1]).with_suffix(".compare.json"), "w"), indent=1, default=float)

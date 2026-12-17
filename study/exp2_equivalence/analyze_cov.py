"""Exp 2 follow-up: per-layer profile test with the full covariance between layers, and the largest per-layer pull.
The diagonal chi-square of analyze.py ignores correlations between layers; this recomputes it from the saved per-event
layer energies. Usage: analyze_cov.py <handwritten.npz> <g4spec run_dir> <second g4spec run_dir>"""
import pathlib, sys
import numpy as np, pyarrow.parquet as pq
from scipy import stats

def load(d):
    d = pathlib.Path(d); n = pq.read_table(d / "events.parquet").num_rows; c = pq.read_table(d / "cells.parquet").to_pandas()
    lay = np.zeros((n, 50)); np.add.at(lay, (c["event"].to_numpy(), c["copy"].to_numpy()), c["edep_MeV"].to_numpy()); return lay

def test(a, b, label):
    na, nb = len(a), len(b); p = a.shape[1]; d = a.mean(0) - b.mean(0)
    va, vb = a.var(0, ddof=1) / na, b.var(0, ddof=1) / nb
    diag = float((d ** 2 / (va + vb)).sum())
    S = np.cov(a, rowvar=False) / na + np.cov(b, rowvar=False) / nb
    full = float(d @ np.linalg.solve(S, d))
    pulls = d / np.sqrt(va + vb); k = int(np.argmax(abs(pulls)))
    adj = float(np.mean([np.corrcoef(a, rowvar=False)[i, i + 1] for i in range(p - 1)]))
    print(f"{label}: diagonal chi2 {diag:.1f} (p {stats.chi2.sf(diag, p):.2f}); full-covariance chi2 {full:.1f} "
          f"(p {stats.chi2.sf(full, p):.2f}), {p} dof; max |pull| {abs(pulls[k]):.2f} at layer index {k} "
          f"(Sidak-corrected p {1 - (1 - 2 * stats.norm.sf(abs(pulls[k]))) ** p:.2f}); mean adjacent-layer correlation {adj:.2f}")

hw = np.load(sys.argv[1])["layers"]; A = load(sys.argv[2]); B = load(sys.argv[3])
test(hw, A, "handwritten vs g4spec"); test(A, B, "g4spec seed A vs seed B (control)")

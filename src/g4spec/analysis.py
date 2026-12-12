"""Summary numbers computed from a finished run.  Pure numpy; no Geant4 needed."""
from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np

__all__ = ["sig", "distribution", "histogram", "summarize_run", "summarize_scan"]

MAX_PROFILE_BINS = 1000


def sig(x: float, digits: int = 6) -> float:
    """Round to significant digits (keeps JSON summaries short and stable)."""
    x = float(x)
    if not math.isfinite(x) or x == 0:
        return x if math.isfinite(x) else 0.0
    return float(f"{x:.{digits}g}")


def distribution(x: np.ndarray) -> dict[str, float]:
    """Mean, spread and robust equivalents of a per-event quantity."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n == 0:
        return {"n": 0}
    mean = float(x.mean())
    std = float(x.std(ddof=1)) if n > 1 else 0.0
    q16, q50, q84 = (float(q) for q in np.quantile(x, [0.158655, 0.5, 0.841345]))
    out = {
        "n": n,
        "mean": sig(mean),
        "std": sig(std),
        "sem": sig(std / math.sqrt(n)),
        "median": sig(q50),
        "sigma68": sig((q84 - q16) / 2.0),
        "min": sig(float(x.min())),
        "max": sig(float(x.max())),
    }
    if mean > 0:
        res = std / mean
        out["resolution"] = sig(res)                                   # std / mean
        out["resolution_err"] = sig(res / math.sqrt(2.0 * (n - 1))) if n > 1 else 0.0
    if q50 > 0:
        out["resolution68"] = sig((q84 - q16) / 2.0 / q50)             # robust: half 68% width / median
    return out


def histogram(x: np.ndarray, bins: int = 40) -> dict[str, list]:
    x = np.asarray(x, dtype=float)
    if len(x) == 0:
        return {"edges": [], "counts": []}
    lo, hi = float(x.min()), float(x.max())
    # all values (nearly) equal, e.g. every particle stops in the volume: values may differ only by rounding
    if hi - lo <= 1e-9 * max(abs(lo), abs(hi)):
        hi = lo + (abs(lo) if lo else 1.0)
    counts, edges = np.histogram(x, bins=bins, range=(lo, hi))
    return {"edges": [sig(e) for e in edges], "counts": [int(c) for c in counts]}


def _profile(sums: np.ndarray, n_events: int, grid: Sequence[int], index_volume: str) -> dict[str, Any]:
    mean = sums / max(n_events, 1)
    total = float(mean.sum())
    out: dict[str, Any] = {"index_volume": index_volume, "grid": list(grid), "n_copies": int(len(mean))}
    if total > 0:
        out["peak_copy"] = int(mean.argmax())
        out["mean_copy"] = sig(float((np.arange(len(mean)) * mean).sum() / total), 5)
    if len(mean) <= MAX_PROFILE_BINS:
        out["mean_per_copy"] = [sig(v, 5) for v in mean]
    else:
        out["note"] = f"{len(mean)} copies: per-copy means are in cells.parquet, not repeated here"
    return out


def summarize_run(volumes: list[dict], totals: np.ndarray, profiles: list[np.ndarray], beam_energy: float,
                  particle: str) -> dict[str, Any]:
    """Summary of an energy-deposit run.

    ``totals`` is (events, volumes) in MeV; ``profiles[i]`` holds the summed deposit per copy
    of volume ``i``.
    """
    n = len(totals)
    total = totals.sum(axis=1) if n else np.zeros(0)
    summary: dict[str, Any] = {
        "mode": "run",
        "events": n,
        "beam": {"particle": particle, "energy_MeV": sig(beam_energy)},
        "unit": "MeV",
        "notes": [],
    }
    stats = distribution(total)
    if n:
        stats["fraction_of_beam_energy"] = sig(stats["mean"] / beam_energy)
        stats["events_with_deposit"] = int((total > 0).sum())
        stats["histogram"] = histogram(total)
    summary["total"] = stats
    summary["volumes"] = []
    for i, vol in enumerate(volumes):
        column = totals[:, i] if n else np.zeros(0)
        row = {"name": vol["name"], "material": vol["material"], **distribution(column)}
        if n:
            row["fraction_of_beam_energy"] = sig(row["mean"] / beam_energy)
            row["hit_fraction"] = sig(float((column > 0).mean()), 4)
        if vol["n_index"] > 1:
            row["per_copy"] = _profile(profiles[i], n, vol["grid"], vol["index_volume"])
        summary["volumes"].append(row)
    if 0 < n < 100:
        summary["notes"].append(f"Only {n} events: the resolution estimate has a relative uncertainty of about "
                                f"{100 / math.sqrt(2 * max(n - 1, 1)):.0f}%.")
    if n and stats.get("events_with_deposit", n) < n:
        summary["notes"].append(f"{n - stats['events_with_deposit']} of {n} events deposited nothing in the sensitive volumes.")
    if n and "resolution" in stats and "resolution68" in stats and stats["resolution68"] > 0 \
            and stats["resolution"] > 1.5 * stats["resolution68"]:
        summary["notes"].append("std/mean is much larger than the 68% half-width: the distribution has tails "
                                "(leakage or events that miss). Prefer resolution68 or inspect the histogram.")
    return summary


def summarize_scan(volumes: list[dict], totals: np.ndarray, profiles: list[np.ndarray]) -> dict[str, Any]:
    """Summary of a transport-only scan.  ``totals`` is path length (mm) per (event, volume)."""
    n = len(totals)
    x0 = np.array([v["x0_mm"] for v in volumes], dtype=float)
    lam = np.array([v["lambda_int_mm"] for v in volumes], dtype=float)
    per_event_x0 = (totals / x0).sum(axis=1) if n else np.zeros(0)
    per_event_lam = (totals / lam).sum(axis=1) if n else np.zeros(0)
    def spread(x: np.ndarray) -> dict[str, float]:
        if not len(x):
            return {}
        out = {"mean": sig(float(x.mean()))}
        if len(x) > 1:
            std = float(x.std(ddof=1))
            if std < 1e-9 * max(abs(float(x.mean())), 1e-300):
                std = 0.0
            out.update(min=sig(float(x.min())), max=sig(float(x.max())), std=sig(std))
        return out

    summary: dict[str, Any] = {
        "mode": "scan",
        "events": n,
        "unit": "mm",
        "total": {
            "path_mm": spread(totals.sum(axis=1)) if n else {},
            "x0": spread(per_event_x0),
            "lambda_int": spread(per_event_lam),
        },
        "volumes": [],
        "notes": [],
    }
    for i, vol in enumerate(volumes):
        column = totals[:, i] if n else np.zeros(0)
        mean = float(column.mean()) if n else 0.0
        row = {
            "name": vol["name"], "material": vol["material"],
            "mean_path_mm": sig(mean),
            "x0": sig(mean / x0[i]),
            "lambda_int": sig(mean / lam[i]),
            "crossing_fraction": sig(float((column > 0).mean()), 4) if n else 0.0,
            "sensitive": bool(vol.get("sensitive", False)),
        }
        if vol["n_index"] > 1 and row["mean_path_mm"] > 0:
            row["per_copy"] = _profile(profiles[i], n, vol["grid"], vol["index_volume"])
        summary["volumes"].append(row)
    return summary

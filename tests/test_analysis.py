import json

import numpy as np
import pyarrow.parquet as pq
import pytest

from g4spec import analysis
from g4spec._worker import Recorder, _write_events

VOLUMES = [
    {"name": "scint", "material": "G4_POLYSTYRENE", "n_index": 4, "grid": [1, 1, 4], "index_volume": "scint", "depth": 0},
    {"name": "veto", "material": "G4_Si", "n_index": 1, "grid": [1, 1, 1], "index_volume": "veto", "depth": 0},
]


def test_distribution_and_resolution():
    rng = np.random.default_rng(1)
    x = rng.normal(100.0, 10.0, 20000)
    d = analysis.distribution(x)
    assert d["n"] == 20000
    assert d["mean"] == pytest.approx(100, abs=0.3) and d["std"] == pytest.approx(10, rel=0.03)
    assert d["resolution"] == pytest.approx(0.1, rel=0.03)
    assert d["resolution68"] == pytest.approx(0.1, rel=0.04)            # equals std/mean for a Gaussian
    assert d["resolution_err"] == pytest.approx(0.1 / np.sqrt(2 * 19999), rel=0.05)
    assert analysis.distribution(np.array([])) == {"n": 0}
    assert analysis.distribution(np.array([5.0]))["std"] == 0.0


def test_robust_resolution_ignores_tails():
    rng = np.random.default_rng(2)
    x = np.concatenate([rng.normal(100.0, 2.0, 9500), rng.uniform(0, 100, 500)])   # 5% leakage tail
    d = analysis.distribution(x)
    assert d["resolution"] > 0.1
    assert d["resolution68"] == pytest.approx(0.02, rel=0.25)


def test_histogram_counts_every_event():
    x = np.array([1.0, 2.0, 2.0, 3.0, 10.0])
    h = analysis.histogram(x, bins=9)
    assert sum(h["counts"]) == 5 and len(h["edges"]) == 10 and h["edges"][0] == 1.0 and h["edges"][-1] == 10.0
    assert sum(analysis.histogram(np.full(7, 3.0))["counts"]) == 7      # degenerate range


def test_histogram_values_equal_up_to_rounding():
    # every particle stops in the volume: totals differ only in the last bits (found in Exp 9 calibration)
    x = np.array([15.0, 15.000000000000002, 14.999999999999998, 15.0])
    h = analysis.histogram(x)
    assert sum(h["counts"]) == 4


def test_summarize_run():
    rng = np.random.default_rng(3)
    scint = rng.normal(150.0, 15.0, 4000)
    totals = np.column_stack([scint, np.where(rng.random(4000) < 0.25, 0.1, 0.0)])
    profile = np.array([0.1, 0.5, 0.3, 0.1]) * scint.sum()
    s = analysis.summarize_run(VOLUMES, totals, [profile, np.array([totals[:, 1].sum()])], 1000.0, "e-")
    assert s["events"] == 4000 and s["beam"] == {"particle": "e-", "energy_MeV": 1000.0}
    assert s["total"]["fraction_of_beam_energy"] == pytest.approx(0.15, rel=0.01)   # the sampling fraction
    assert s["total"]["resolution"] == pytest.approx(0.1, rel=0.05)
    assert sum(s["total"]["histogram"]["counts"]) == 4000
    scint_row, veto_row = s["volumes"]
    assert scint_row["hit_fraction"] == 1.0 and veto_row["hit_fraction"] == pytest.approx(0.25, abs=0.03)
    assert scint_row["per_copy"]["peak_copy"] == 1 and scint_row["per_copy"]["mean_copy"] == pytest.approx(1.4)
    assert scint_row["per_copy"]["mean_per_copy"] == pytest.approx(np.array([0.1, 0.5, 0.3, 0.1]) * scint.mean(), rel=1e-4)
    assert "per_copy" not in veto_row
    json.dumps(s)


def test_summarize_run_notes_small_samples_and_tails():
    totals = np.column_stack([np.r_[np.full(45, 100.0), np.zeros(5)], np.zeros(50)])
    s = analysis.summarize_run(VOLUMES, totals, [np.zeros(4), np.zeros(1)], 1000.0, "e-")
    notes = " ".join(s["notes"])
    assert "Only 50 events" in notes and "5 of 50 events deposited nothing" in notes
    empty = analysis.summarize_run(VOLUMES, np.zeros((0, 2)), [np.zeros(4), np.zeros(1)], 1000.0, "e-")
    assert empty["events"] == 0 and empty["total"] == {"n": 0}


def test_summarize_scan():
    volumes = [dict(v, x0_mm=x0, lambda_int_mm=lam) for v, x0, lam in zip(VOLUMES, (400.0, 90.0), (700.0, 450.0), strict=True)]
    totals = np.array([[40.0, 0.9], [40.0, 0.0]])
    s = analysis.summarize_scan(volumes, totals, [np.array([20.0, 20.0, 20.0, 20.0]), np.array([0.9])])
    assert s["total"]["x0"]["mean"] == pytest.approx((0.1 + 0.01 + 0.1) / 2)
    assert s["volumes"][0]["x0"] == pytest.approx(0.1) and s["volumes"][0]["crossing_fraction"] == 1.0
    assert s["volumes"][1]["crossing_fraction"] == 0.5 and s["volumes"][1]["mean_path_mm"] == pytest.approx(0.45)


def test_recorder_accumulates_and_writes_parquet(tmp_path):
    job = {"mode": "run", "events": 40000, "scored": VOLUMES, "cells": True}
    rec = Recorder(job, tmp_path)
    rng = np.random.default_rng(4)
    expected = np.zeros((40000, 2))
    for event in range(40000):                       # more events than the initial buffer, so it must grow
        rec.primaries.extend((1000.0, 0.0, 0.0, -100.0, 0.0, 0.0, 1.0))
        for copy in rng.choice(4, size=2, replace=False):
            value = float(rng.random())
            rec.ev.append(event), rec.vol.append(0), rec.copy.append(int(copy)), rec.val.append(value)
            expected[event, 0] += value
        if event % 3 == 0:
            rec.ev.append(event), rec.vol.append(1), rec.copy.append(0), rec.val.append(0.5)
            expected[event, 1] += 0.5
        if event % 7000 == 0:
            rec.flush()
    rec.close()
    assert rec.totals[:40000] == pytest.approx(expected)
    assert rec.profiles[0].sum() == pytest.approx(expected[:, 0].sum()) and rec.out_of_range == 0
    cells = pq.read_table(tmp_path / "cells.parquet").to_pandas()
    assert len(cells) == rec.n_cells == 80000 + 13334
    assert set(cells["volume"].unique()) == {"scint", "veto"}
    assert cells.groupby("volume", observed=True)["edep_MeV"].sum()["veto"] == pytest.approx(13334 * 0.5)
    _write_events(rec, job, tmp_path / "events.parquet", 40000, {})
    events = pq.read_table(tmp_path / "events.parquet").to_pandas()
    assert list(events.columns[-3:]) == ["edep_total_MeV", "edep_scint_MeV", "edep_veto_MeV"]
    assert events["edep_total_MeV"].to_numpy() == pytest.approx(expected.sum(axis=1))
    assert (events["primary_z_mm"] == -100.0).all() and len(events) == 40000


def test_recorder_writes_an_empty_cells_file_when_nothing_was_hit(tmp_path):
    rec = Recorder({"mode": "scan", "events": 3, "scored": VOLUMES, "cells": True}, tmp_path)
    rec.close()
    table = pq.read_table(tmp_path / "cells.parquet")
    assert table.num_rows == 0 and table.column_names == ["event", "volume", "copy", "path_mm"]

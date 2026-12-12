"""Full-physics checks against textbook numbers.

These need the Geant4 physics datasets (`g4spec setup-data`) and are skipped without
them.  The bands are deliberately wide: they are meant to catch a broken pipeline (wrong
units, wrong scoring volume, lost events), not to tune physics.

References for the expectations:
  * sampling fraction and resolution of 2 mm Pb / 4 mm scintillator: the LHCb ECAL uses
    this structure and quotes sigma/E = 10%/sqrt(E) (+) 1%;
  * shower maximum t_max = ln(E/Ec) - 0.5 radiation lengths for electrons, Ec(Pb) = 7.4 MeV;
  * minimum-ionising loss in polystyrene: 2.05 MeV/cm (most probable loss in 1 cm: about 1.8 MeV).
"""
import pathlib

import pyarrow.parquet as pq
import pytest

from g4spec import cli, runner
from g4spec.spec import parse_text

from conftest import box, world

pytestmark = [pytest.mark.geant4, pytest.mark.physics, pytest.mark.slow]


def calorimeter(energy: str, events: int, seed: int = 1) -> dict:
    spec = parse_text(cli.example_text("sampling_calorimeter"))
    spec["source"]["energy"] = energy
    spec["run"] = {"events": events, "seed": seed}
    return spec


def completed(result):
    assert result["state"] == "completed", result.get("error") or result
    return result["summary"]


def test_sampling_calorimeter_at_1_gev():
    summary = completed(runner.run(calorimeter("1 GeV", 400)))
    total = summary["total"]
    assert summary["events"] == 400 and total["events_with_deposit"] == 400
    assert 0.08 < total["fraction_of_beam_energy"] < 0.25          # sampling fraction for showers
    assert 0.06 < total["resolution68"] < 0.16                     # about 10% at 1 GeV
    assert total["max"] < 1000.0                                   # energy conservation
    profile = summary["volumes"][0]["per_copy"]
    assert profile["n_copies"] == 50 and 5 <= profile["peak_copy"] <= 18    # shower maximum near 4.4 X0
    assert profile["mean_per_copy"][profile["peak_copy"]] > 5 * profile["mean_per_copy"][45]
    assert summary["geant4_overlap_check"]["n_overlapping"] == 0
    assert summary["timing"]["events_per_s"] > 0


def test_resolution_improves_as_one_over_sqrt_e():
    low = completed(runner.run(calorimeter("0.5 GeV", 400)))["total"]
    high = completed(runner.run(calorimeter("2 GeV", 400)))["total"]
    assert high["mean"] / low["mean"] == pytest.approx(4.0, rel=0.08)       # linear response
    ratio = low["resolution68"] / high["resolution68"]
    assert 1.4 < ratio < 2.8                                                # sqrt(4) = 2 for a stochastic term


def test_events_table_matches_summary():
    result = runner.run(calorimeter("1 GeV", 100))
    summary = completed(result)
    run_dir = pathlib.Path(result["run_dir"])
    events = pq.read_table(run_dir / "events.parquet").to_pandas()
    cells = pq.read_table(run_dir / "cells.parquet").to_pandas()
    assert len(events) == 100 and (events["primary_energy_MeV"] == 1000.0).all()
    assert events["edep_total_MeV"].mean() == pytest.approx(summary["total"]["mean"], rel=1e-5)
    per_event = cells.groupby("event")["edep_MeV"].sum()
    assert per_event.to_numpy() == pytest.approx(events["edep_scintillator_MeV"].to_numpy(), rel=1e-9)
    assert cells["copy"].between(0, 49).all() and (cells["edep_MeV"] > 0).all()


def test_muon_in_a_scintillator_tile():
    spec = world([box("tile", ["10 cm", "10 cm", "1 cm"], material="G4_POLYSTYRENE", sensitive=True)],
                 size=("50 cm", "50 cm", "50 cm"))
    spec["source"] = {"particle": "mu-", "energy": "10 GeV", "position": [0, 0, "-20 cm"]}
    spec["physics"] = {"list": "FTFP_BERT", "production_cut": "0.1 mm"}
    spec["run"] = {"events": 2000, "seed": 3}
    summary = completed(runner.run(spec))
    tile = summary["volumes"][0]
    assert tile["hit_fraction"] == 1.0
    assert 1.5 < tile["median"] < 2.4                               # MeV; Landau peak about 1.8, mean about 2.1
    assert tile["mean"] > tile["median"]                            # the Landau tail


def test_homogeneous_crystal_contains_an_electron_shower():
    spec = world([box("block", ["20 cm", "20 cm", "25 cm"], [0, 0, "12.5 cm"], "G4_PbWO4", sensitive=True)],
                 size=("60 cm", "60 cm", "1 m"))
    spec["source"] = {"particle": "e-", "energy": "1 GeV", "position": [0, 0, "-10 cm"]}
    spec["run"] = {"events": 300, "seed": 5}
    total = completed(runner.run(spec))["total"]
    assert total["fraction_of_beam_energy"] > 0.93                  # 28 X0 deep, 9 Moliere radii wide
    assert total["resolution68"] < 0.03
    assert total["max"] <= 1000.0 * (1 + 1e-9)                      # never more than the beam energy


def test_photon_full_absorption_peak():
    spec = world([{"name": "crystal", "shape": {"type": "tube", "rmax": "10 cm", "length": "20 cm"},
                   "material": "G4_SODIUM_IODIDE", "position": [0, 0, "10 cm"], "sensitive": True}],
                 size=("60 cm", "60 cm", "80 cm"))
    spec["source"] = {"particle": "gamma", "energy": "661.7 keV", "position": [0, 0, "-5 cm"]}
    spec["physics"] = {"list": "FTFP_BERT_EMZ", "production_cut": "0.1 mm"}
    spec["run"] = {"events": 3000, "seed": 7}
    result = runner.run(spec)
    completed(result)
    events = pq.read_table(pathlib.Path(result["run_dir"]) / "events.parquet").to_pandas()
    edep = events["edep_total_MeV"]
    assert edep.max() == pytest.approx(0.6617, abs=1e-6)            # nothing above the photon energy
    assert (edep > 0.6617 - 1e-4).mean() > 0.5                      # a large crystal: most photons fully absorbed


def test_physics_run_is_reproducible_and_cached():
    first = runner.run(calorimeter("1 GeV", 40, seed=9))
    assert runner.run(calorimeter("1 GeV", 40, seed=9)).get("cached") is True
    again = runner.run(calorimeter("1 GeV", 40, seed=9), force=True)
    other = runner.run(calorimeter("1 GeV", 40, seed=10))
    assert again["provenance"]["data_sha256"] == first["provenance"]["data_sha256"]
    assert other["provenance"]["data_sha256"] != first["provenance"]["data_sha256"]
    assert first["provenance"]["physics"] == {"list": "FTFP_BERT", "production_cut": 0.7}
    assert "G4LEDATA" in first["provenance"]["datasets"] or "GEANT4_DATA_DIR" in first["provenance"]["datasets"]


def test_time_budget_on_a_physics_run():
    result = runner.run(calorimeter("5 GeV", 1_000_000), max_seconds=5)
    assert result["state"] == "stopped" and 0 < result["events_done"] < 1_000_000
    assert "time budget" in " ".join(result["summary"]["notes"])


def test_unknown_particle_for_the_physics_list_fails_cleanly():
    spec = calorimeter("1 GeV", 5)
    spec["source"]["particle"] = "phononL"                           # defined in Geant4, but not built by FTFP_BERT
    result = runner.run(spec)
    assert result["state"] == "failed" and result["error"]["code"] == "PARTICLE_UNKNOWN"

"""g4spec against real Geant4.

Everything here uses transport only (geantinos), so it needs geant4-pybind but none of
the physics datasets.  The point is to show that the geometry g4spec validates and
ray-traces in Python is exactly the geometry Geant4 builds from the compiled GDML.
"""
import json
import pathlib
import time

import numpy as np
import pyarrow.parquet as pq
import pytest

from g4spec import cli, runner
from g4spec.geometry import GeometryModel, path_lengths
from g4spec.materials import resolve_materials
from g4spec.spec import load_spec
from g4spec.validate import validate

from conftest import ZOO, box, world

pytestmark = pytest.mark.geant4


def probe(spec, points=(), **options):
    result = runner.start(spec, "probe", probe={"points": [list(map(float, p)) for p in points]},
                          wait_seconds=None, **options)
    assert result["state"] == "completed", result
    return json.loads((pathlib.Path(result["run_dir"]) / "probe.json").read_text())


@pytest.fixture(scope="module")
def zoo():
    spec, issues = load_spec(ZOO)
    assert spec is not None, issues
    return spec, GeometryModel(spec)


def test_solids_and_materials_match_geant4(zoo):
    spec, model = zoo
    report = probe(ZOO)
    materials, _ = resolve_materials(spec)
    assert set(report["volumes"]) == set(model.placements)
    for name, row in report["volumes"].items():
        placement = model.placements[name]
        assert row["solid_volume_mm3"] == pytest.approx(placement.solid.volume(), rel=1e-9), name
        material = materials[placement.material]
        assert row["material"] == placement.material
        assert row["density_g_cm3"] == pytest.approx(material.density_g_cm3, rel=1e-12)
        assert row["x0_mm"] == pytest.approx(material.x0_cm * 10, rel=1e-12), name
        assert row["lambda_int_mm"] == pytest.approx(material.lambda_int_cm * 10, rel=1e-12), name
    assert report["overlaps"]["n_overlapping"] == 0 and report["overlaps"]["checked"] == 63


def test_point_location_matches_geant4_navigator(zoo):
    """Rotations, nesting, repeats and copy numbers: the Geant4 navigator and g4spec agree on every point."""
    spec, model = zoo
    rng = np.random.default_rng(3)
    clouds = [rng.uniform(-999, 999, size=(8000, 3))]
    for name in model.placements:                       # extra points around every volume, however small
        lo, hi = model.world_bounds(name)
        clouds.append(rng.uniform(lo, hi, size=(700, 3)))
    points = np.vstack(clouds)
    points = points[np.all(np.abs(points) < 999.9, axis=1)]
    geant4 = [tuple(x) for x in probe(ZOO, points)["located"]]
    assert model.locate(points) == geant4
    assert {name for name, _ in geant4} == set(model.placements)     # every volume was actually sampled


def test_ray_paths_match_geant4_tracking(zoo):
    """Per event, volume and copy: the path a geantino travels in Geant4 equals the Python ray trace."""
    spec, model = zoo
    result = runner.scan(ZOO, events=1500)
    assert result["state"] == "completed"
    run_dir = pathlib.Path(result["run_dir"])
    events = pq.read_table(run_dir / "events.parquet").to_pandas()
    cells = pq.read_table(run_dir / "cells.parquet").to_pandas()
    geant4 = {(e, v, c): p for e, v, c, p in zip(cells["event"], cells["volume"], cells["copy"], cells["path_mm"], strict=True)}
    python = {}
    for row in events.itertuples():
        trace = model.trace([row.primary_x_mm, row.primary_y_mm, row.primary_z_mm],
                            [row.primary_dx, row.primary_dy, row.primary_dz])
        for (volume, copy), length in path_lengths(trace).items():
            python[(row.event, volume, copy)] = length
    assert set(geant4) == set(python) and len(geant4) > 2500
    worst = max(abs(geant4[k] - python[k]) for k in geant4)
    assert worst < 1e-6                                              # mm
    assert len({k[1] for k in geant4}) >= len(model.placements) - 2  # nearly every volume was crossed
    # the summary is consistent with the per-event table
    assert events["path_total_mm"].mean() == pytest.approx(result["summary"]["total"]["path_mm"]["mean"], rel=1e-5)
    x0 = result["summary"]["total"]["x0"]
    assert events["x0_total"].mean() == pytest.approx(x0["mean"], rel=1e-5) and x0["max"] > 10 * x0["min"]


def test_ray_through_nested_volumes_matches_geant4(zoo):
    """A ray aimed through shell -> core -> pellet (a rotated daughter two levels deep)."""
    from g4spec.spec import parse_text

    spec, model = zoo
    aimed = parse_text(ZOO.read_text())
    aimed["source"] = {"particle": "e-", "energy": "1 GeV", "position": ["-47 cm", "-52 cm", "-90 cm"], "direction": [0.02, -0.01, 1]}
    result = runner.scan(aimed)
    geant4 = {v["name"]: v["mean_path_mm"] for v in result["summary"]["volumes"] if v["mean_path_mm"] > 0}
    trace = model.trace([-470, -520, -900], [0.02, -0.01, 1])
    python: dict = {}
    for segment in trace:
        python[segment["volume"]] = python.get(segment["volume"], 0.0) + segment["length"]
    assert set(geant4) == set(python)
    assert set(python) == {"world", "slab", "shell", "core", "pellet"}
    for name in geant4:
        assert geant4[name] == pytest.approx(python[name], rel=5e-6), name    # summaries are rounded to 6 digits
    # there is a 1 cm air gap between the shell (rmin 20 cm) and the core (r 19 cm)
    assert [s["volume"] for s in trace] == ["world", "slab", "world", "shell", "world", "core", "pellet", "core",
                                            "world", "shell", "world"]


def test_scan_reproduces_the_validation_preview(calo):
    """The beam-axis numbers shown at validation time are the ones Geant4 gets."""
    preview = validate(calo).summary["beam_axis"]
    result = runner.scan(calo)
    summary = result["summary"]
    assert summary["events"] == 1                                    # pencil beam: one ray is enough
    assert summary["total"]["x0"]["mean"] == pytest.approx(preview["total_x0"], rel=1e-5)
    assert summary["total"]["lambda_int"]["mean"] == pytest.approx(preview["total_lambda_int"], rel=1e-5)
    by_volume = {v["name"]: v for v in summary["volumes"]}
    assert by_volume["absorber"]["mean_path_mm"] == pytest.approx(100.0)
    assert by_volume["scintillator"]["per_copy"]["mean_per_copy"] == pytest.approx([4.0] * 50)
    assert summary["geant4_overlap_check"] == {"placements": 100, "checked": 100, "sampled": False, "n_overlapping": 0}


OVERLAP_CASES = {
    "boxes overlapping by 1 um": ([box("a", ["10 cm"] * 3), box("b", ["10 cm"] * 3, [0, 0, "99.999 mm"])], False),
    "boxes touching": ([box("a", ["10 cm"] * 3), box("b", ["10 cm"] * 3, [0, 0, "100 mm"])], True),
    "rotated boxes crossing": ([box("a", ["20 cm", "2 cm", "2 cm"]),
                                box("b", ["20 cm", "2 cm", "2 cm"], [0, 0, "1.9 cm"], rotation=[0, 0, "45 deg"])], False),
    "rotated boxes clear": ([box("a", ["20 cm", "2 cm", "2 cm"]),
                             box("b", ["20 cm", "2 cm", "2 cm"], [0, 0, "2.1 cm"], rotation=[0, 0, "45 deg"])], True),
    "tube out of the world": ([{"name": "t", "shape": {"type": "tube", "rmax": "10 cm", "length": "50 cm"},
                                "material": "G4_Fe", "position": [0, 0, "1.8 m"]}], False),
    "tube grid, pitch too small": ([{"name": "s", "shape": {"type": "tube", "rmax": "5 mm", "length": "20 cm"},
                                     "material": "G4_Fe", "repeat": {"count": [6, 6, 1], "pitch": ["9.9 mm", "1 cm", 0]}}], False),
    "sibling inside sibling": ([box("house", ["10 cm"] * 3), {"name": "inner", "shape": {"type": "sphere", "rmax": "2 cm"},
                                                              "material": "G4_Si", "position": ["1 cm", 0, 0]}], False),
    "daughter poking into a tube's hole": ([{"name": "p", "shape": {"type": "tube", "rmax": "10 cm", "rmin": "5 cm", "length": "20 cm"},
                                             "material": "G4_Al"}, box("d", ["2 cm"] * 3, ["5.5 cm", 0, 0], parent="p")], False),
    "daughter in a tube's wall": ([{"name": "p", "shape": {"type": "tube", "rmax": "10 cm", "rmin": "5 cm", "length": "20 cm"},
                                    "material": "G4_Al"}, box("d", ["2 cm"] * 3, ["7.5 cm", 0, 0], parent="p")], True),
    "cone and trapezoid overlapping": ([{"name": "c", "shape": {"type": "cone", "rmax1": "5 cm", "rmax2": "10 cm", "length": "20 cm"}, "material": "G4_Fe"},
                                        {"name": "t", "shape": {"type": "trd", "x1": "10 cm", "x2": "4 cm", "y1": "10 cm", "y2": "4 cm", "length": "10 cm"},
                                         "material": "G4_Fe", "position": ["9 cm", 0, "8 cm"]}], False),
}


@pytest.mark.parametrize("case", OVERLAP_CASES)
def test_overlap_verdict_matches_geant4(case):
    """g4spec's pre-run check and Geant4's own CheckOverlaps reach the same verdict."""
    volumes, expected_ok = OVERLAP_CASES[case]
    spec = world(volumes)
    ours = not [i for i in validate(spec).errors if i.code in ("VOLUME_OVERLAP", "VOLUME_OUTSIDE_PARENT")]
    geant4 = probe(spec, allow_overlaps=True)["overlaps"]["n_overlapping"] == 0
    assert ours == expected_ok and geant4 == expected_ok


def test_overlaps_block_a_scan_unless_explicitly_allowed(calo):
    calo["volumes"][1]["position"] = [0, 0, "3 mm"]
    assert runner.scan(calo)["state"] == "invalid"
    forced = runner.scan(calo, allow_overlaps=True)
    assert forced["state"] == "completed"
    assert forced["summary"]["geant4_overlap_check"]["n_overlapping"] == 100   # Geant4 sees them too


def test_same_seed_same_data_and_cache(zoo):
    first = runner.scan(ZOO, events=400, seed=11)
    again = runner.scan(ZOO, events=400, seed=11)
    assert again.get("cached") is True and again["run_id"] == first["run_id"]
    rerun = runner.scan(ZOO, events=400, seed=11, force=True)
    assert "cached" not in rerun
    assert rerun["provenance"]["data_sha256"] == first["provenance"]["data_sha256"]
    other = runner.scan(ZOO, events=400, seed=12)
    assert other["run_id"] != first["run_id"]
    assert other["provenance"]["data_sha256"] != first["provenance"]["data_sha256"]


def test_provenance_record(calo):
    result = runner.scan(calo)
    run_dir = pathlib.Path(result["run_dir"])
    prov = json.loads((run_dir / "provenance.json").read_text())
    spec, _ = load_spec(calo)
    assert prov["spec_sha256"] == spec.with_run(events=1).spec_hash()
    assert prov["geometry_sha256"] == spec.geometry_hash()
    assert prov["seed"] == 42 and prov["events_completed"] == 1 and prov["mode"] == "scan"
    assert prov["versions"]["geant4"].startswith("geant4-") and prov["versions"]["geant4_pybind"] == runner.pybind_version()
    assert prov["random_engine"] == "MixMaxRng" and prov["run_manager"] == "Serial"
    assert "transport-only" in prov["datasets"]["mode"]
    import hashlib

    for name, meta in prov["files"].items():                         # recorded hashes match the files on disk
        if name != "summary.json":
            assert hashlib.sha256((run_dir / name).read_bytes()).hexdigest() == meta["sha256"], name
    assert prov["gdml_sha256"] == prov["files"]["geometry.gdml"]["sha256"]
    assert {"spec.json", "geometry.gdml", "validation.json", "job.json", "g4.log", "status.json"} <= {p.name for p in run_dir.iterdir()}
    assert json.loads((run_dir / "spec.json").read_text())["volumes"][0]["shape"]["size"] == ["200.0 mm", "200.0 mm", "2.0 mm"]


def test_time_budget_stops_cleanly():
    result = runner.scan(ZOO, events=2_000_000, max_seconds=1.0)
    assert result["state"] == "stopped"
    assert 0 < result["events_done"] < 2_000_000
    summary = result["summary"]
    assert summary["completed"] is False and summary["events"] == result["events_done"]
    assert "time budget" in " ".join(summary["notes"])
    events = pq.read_table(pathlib.Path(result["run_dir"]) / "events.parquet")
    assert events.num_rows == result["events_done"]


def test_background_run_progress_and_cancel():
    started = runner.scan(ZOO, events=3_000_000, wait_seconds=0)
    assert started["state"] in ("starting", "running")
    run_id = started["run_id"]
    deadline = time.time() + 30
    while time.time() < deadline:
        current = runner.status(run_id)
        if current["state"] == "running" and current.get("events_done", 0) > 0:
            break
        time.sleep(0.2)
    assert current["state"] == "running" and current["progress"]["rate_hz"] > 0
    assert runner.list_runs()[0]["run_id"] == run_id
    stopped = runner.cancel(run_id)
    assert stopped["state"] == "stopped" and "cancelled" in " ".join(stopped["summary"]["notes"])
    assert stopped["summary"]["events"] == stopped["events_done"] > 0


def test_large_geometry_scan():
    cells = {"name": "cell", "shape": {"type": "box", "size": ["3 cm", "3 cm", "4 mm"]}, "material": "G4_POLYSTYRENE",
             "position": [0, 0, "3 mm"], "repeat": {"count": [20, 20, 50], "pitch": ["3 cm", "3 cm", "6 mm"]}, "sensitive": True}
    plates = {"name": "plate", "shape": {"type": "box", "size": ["60 cm", "60 cm", "2 mm"]}, "material": "G4_Pb",
              "repeat": {"count": 50, "pitch": "6 mm", "axis": "z"}}
    spec = world([cells, plates], size=("2 m", "2 m", "2 m"))
    spec["source"] = {"particle": "e-", "energy": "1 GeV", "position": ["1.5 cm", "1.5 cm", "-90 cm"]}
    result = runner.scan(spec)
    assert result["state"] == "completed"
    by_volume = {v["name"]: v for v in result["summary"]["volumes"]}
    assert by_volume["cell"]["mean_path_mm"] == pytest.approx(200.0) and by_volume["plate"]["mean_path_mm"] == pytest.approx(100.0)
    check = result["summary"]["geant4_overlap_check"]
    assert check["placements"] == 20050 and check["sampled"] and check["n_overlapping"] == 0
    # the ray runs through the cell column at ix = iy = 10: copy = 10 + 20 * (10 + 20 * iz)
    cells_table = pq.read_table(pathlib.Path(result["run_dir"]) / "cells.parquet").to_pandas()
    hit = sorted(cells_table[cells_table["volume"] == "cell"]["copy"])
    assert hit == [10 + 20 * (10 + 20 * iz) for iz in range(50)]


@pytest.mark.parametrize("name", cli.EXAMPLES)
def test_examples_validate_and_scan(name):
    text = cli.example_text(name)
    report = validate(text)
    assert report.ok and not report.warnings, report.format()
    result = runner.scan(text, events=200)
    assert result["state"] == "completed", result
    assert result["summary"]["geant4_overlap_check"]["n_overlapping"] == 0
    crossed = {v["name"] for v in result["summary"]["volumes"] if v["mean_path_mm"] > 0 and v["sensitive"]}
    assert crossed, "the source should reach at least one sensitive volume"


def test_physics_run_reports_missing_datasets_cleanly(calo, monkeypatch):
    """Without the datasets a physics run must be refused with a reason and a fix, not crash."""
    monkeypatch.setattr(runner, "_DATA_STATUS", {"available": False, "geant4_pybind": "x", "pinned": True,
                                                 "reason": "Geant4 physics datasets are not installed",
                                                 "hint": runner.DATA_HINT})
    result = runner.run(calo)
    assert result["state"] == "blocked" and result["error"]["code"] == "GEANT4_DATA_MISSING"
    assert "setup-data" in result["error"]["hint"]
    assert cli.format_result(result).startswith("cannot start: GEANT4_DATA_MISSING")


def test_physics_list_that_cannot_be_built_is_reported(calo, tmp_path):
    """Run-mode worker with the nuclide stub but no electromagnetic data: Geant4 cannot build FTFP_BERT.

    This is the furthest a physics run gets without datasets, and it must end in a clear error.
    """
    def mutate(job):
        job["mode"] = "run"
        job["scored"] = [v for v in job["scored"] if v["sensitive"]]

    code, status = _rerun_with_broken_job(calo, tmp_path, mutate)
    assert code == 1 and status["state"] == "failed"
    assert status["error"]["code"] == "PHYSICS_LIST_FAILED" and "FTFP_BERT" in status["error"]["message"]
    assert "g4spec doctor" in status["error"]["hint"]


def _rerun_with_broken_job(calo, tmp_path, mutate):
    """Run a real worker on a hand-damaged job file, to exercise the failure paths."""
    import os
    import shutil
    import subprocess
    import sys

    good = pathlib.Path(runner.scan(calo)["run_dir"])
    broken = good.parent / "broken-scan-0000000000"
    shutil.copytree(good, broken)
    job = json.loads((broken / "job.json").read_text())
    job["run_id"] = broken.name
    mutate(job)
    (broken / "job.json").write_text(json.dumps(job))
    (broken / "status.json").write_text(json.dumps({"run_id": broken.name, "mode": "scan", "state": "starting"}))
    for name in ("worker.pid", "summary.json", "provenance.json"):
        (broken / name).unlink(missing_ok=True)
    stub = broken / "_no_physics_data"
    env = {**os.environ, "GEANT4_DATA_DIR": str(stub), "G4ENSDFSTATEDATA": str(stub), "CI": "false"}
    with open(broken / "g4.log", "w") as log:
        code = subprocess.run([sys.executable, "-m", "g4spec._worker", str(broken)], stdin=subprocess.DEVNULL,
                              stdout=log, stderr=subprocess.STDOUT, env=env, timeout=120).returncode
    return code, runner.status(broken.name)


def test_fatal_geant4_exception_becomes_a_structured_failure(calo, tmp_path):
    """Geant4 aborts the process on a fatal G4Exception; the caller must still get a clear error."""
    def mutate(job):
        job["scored"][1]["name"] = "no_such_volume"

    code, status = _rerun_with_broken_job(calo, tmp_path, mutate)
    assert code != 0 and status["state"] == "failed"
    assert status["error"]["code"] == "GEANT4_FATAL"
    assert "no_such_volume" in status["error"]["message"]
    assert status["error"]["geant4_exception"]["severity"] == "fatal" and status["log_tail"]


def test_python_error_inside_a_geant4_callback_is_reported(calo, tmp_path):
    def mutate(job):
        job["scored"][1]["depth"] = "not a number"

    code, status = _rerun_with_broken_job(calo, tmp_path, mutate)
    assert code == 1 and status["state"] == "failed"
    assert status["error"]["code"] == "WORKER_EXCEPTION" and "ValueError" in status["error"]["message"]


def test_identical_requests_in_parallel_share_one_run(calo):
    """Agents often fire the same call twice; both must get the same complete result."""
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda _: runner.scan(calo, events=3), range(6)))
    assert {r["state"] for r in results} == {"completed"}
    assert len({r["run_id"] for r in results}) == 1
    assert len({json.dumps(r["summary"], sort_keys=True) for r in results}) == 1
    assert len(runner.list_runs()) == 1
    leftovers = [p.name for p in runner.runs_dir().iterdir() if p.name.startswith(".staging")]
    assert leftovers == []

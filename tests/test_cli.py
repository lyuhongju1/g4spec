import json
import subprocess
import sys

import pytest

from g4spec import cli

from conftest import CALO


def run_cli(*args, stdin=None):
    proc = subprocess.run([sys.executable, "-m", "g4spec", *map(str, args)], input=stdin, capture_output=True, text=True, timeout=300)
    return proc.returncode, proc.stdout, proc.stderr


@pytest.fixture
def spec_file(tmp_path):
    path = tmp_path / "calo.yaml"
    path.write_text(CALO)
    return path


def test_guide_schema_examples():
    code, out, _ = run_cli("guide")
    assert code == 0 and out.startswith("# Writing a g4spec simulation") and "full lengths" in out
    code, out, _ = run_cli("schema")
    assert code == 0 and json.loads(out)["title"] == "Spec"
    code, out, _ = run_cli("examples", "--json")
    assert [e["name"] for e in json.loads(out)] == list(cli.EXAMPLES)
    code, out, _ = run_cli("examples", "crystal_calorimeter")
    assert code == 0 and "G4_PbWO4" in out
    code, _, err = run_cli("examples", "nope")
    assert code == 1 and "sampling_calorimeter" in err


def test_example_can_be_saved_and_validated(tmp_path):
    target = tmp_path / "telescope.yaml"
    assert run_cli("examples", "silicon_telescope", "-o", target)[0] == 0
    code, out, _ = run_cli("validate", target)
    assert code == 0 and "OK: 0 error(s), 0 warning(s)" in out and "SENSITIVE" in out


def test_materials():
    code, out, _ = run_cli("materials", "tungsten", "--limit", "3")
    assert code == 0 and "G4_W" in out.splitlines()[1] and "19.3" in out
    code, out, _ = run_cli("materials", "lead", "--json")
    assert json.loads(out)[0] == {"name": "G4_Pb", "density_g_cm3": 11.35, "x0_cm": 0.561253, "lambda_int_cm": 18.2479,
                                  "state": "solid", "source": "nist"}
    assert "Define your own" in run_cli("materials", "unobtainium")[1]


def test_validate_exit_codes_and_json(spec_file, tmp_path):
    code, out, _ = run_cli("validate", spec_file, "--json")
    payload = json.loads(out)
    assert code == 0 and payload["ok"] and payload["summary"]["beam_axis"]["total_x0"] == pytest.approx(18.3, abs=0.05)
    bad = tmp_path / "bad.yaml"
    bad.write_text(CALO.replace("position: [0, 0, 4 mm]", "position: [0, 0, 3 mm]"))
    code, out, _ = run_cli("validate", bad)
    assert code == 1 and "VOLUME_OVERLAP" in out and "INVALID: 1 error(s)" in out
    code, out, _ = run_cli("validate", "-", stdin=CALO)                # spec on stdin
    assert code == 0 and "OK:" in out
    assert run_cli("validate", tmp_path / "missing.yaml")[0] == 1
    assert run_cli("validate")[0] == 2                                  # usage error


def test_compile(spec_file, tmp_path):
    out_path = tmp_path / "geo.gdml"
    code, out, _ = run_cli("compile", spec_file, "-o", out_path, "--json")
    payload = json.loads(out)
    assert code == 0 and out_path.read_text().startswith("<?xml") and payload["bytes"] == out_path.stat().st_size
    bad = tmp_path / "bad.yaml"
    bad.write_text(CALO.replace("G4_Pb", "lead"))
    code, _, err = run_cli("compile", bad, "-o", tmp_path / "never.gdml")
    assert code == 1 and "MATERIAL_UNKNOWN" in err and not (tmp_path / "never.gdml").exists()


@pytest.mark.geant4
def test_scan_status_and_runs(spec_file, tmp_path):
    runs = tmp_path / "cli_runs"
    code, out, _ = run_cli("scan", spec_file, "--runs-dir", runs)
    assert code == 0 and "[completed]" in out and "18.3024 X0" in out and "SENSITIVE" in out
    code, out, _ = run_cli("scan", spec_file, "--runs-dir", runs, "--json")
    payload = json.loads(out)
    assert payload["cached"] is True
    code, out, _ = run_cli("status", payload["run_id"], "--runs-dir", runs)
    assert code == 0 and payload["run_id"] in out
    code, out, _ = run_cli("runs", "--runs-dir", runs, "--json")
    assert [r["run_id"] for r in json.loads(out)] == [payload["run_id"]]
    assert run_cli("status", "nope", "--runs-dir", runs)[0] == 1


@pytest.mark.geant4
def test_scan_refuses_an_invalid_spec(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text(CALO.replace("position: [0, 0, 4 mm]", "position: [0, 0, 3 mm]"))
    code, out, _ = run_cli("scan", bad)
    assert code == 1 and "VOLUME_OVERLAP" in out and "nothing was run" in out


def test_doctor():
    code, out, _ = run_cli("doctor", "--json")
    info = json.loads(out)
    assert code == 0 and info["can_validate"] and info["g4spec"]
    assert isinstance(info["can_run_physics"], bool)
    if not info["can_run_physics"]:
        assert info["data"]["reason"] and info["data"]["hint"]
    assert "validate / compile GDML : yes" in run_cli("doctor")[1]


def test_format_result_for_each_state():
    assert "2 / 10 events" in cli.format_result({"run_id": "r", "state": "running", "events_done": 2, "events_requested": 10,
                                                  "progress": {"elapsed_s": 1.0, "eta_s": 4.0}})
    failed = cli.format_result({"run_id": "r", "state": "failed", "error": {"code": "GEANT4_FATAL", "message": "boom", "hint": "look"},
                                "log_tail": ["last line"]})
    assert "error GEANT4_FATAL: boom" in failed and "| last line" in failed
    summary = {"mode": "run", "events": 100, "timing": {"wall_s": 2.0, "events_per_s": 50.0},
               "beam": {"particle": "e-", "energy_MeV": 1000.0}, "physics": {"list": "FTFP_BERT"},
               "total": {"n": 100, "mean": 150.0, "std": 15.0, "fraction_of_beam_energy": 0.15, "resolution": 0.1,
                         "resolution_err": 0.007, "resolution68": 0.09},
               "volumes": [{"name": "scint", "n": 100, "mean": 150.0, "hit_fraction": 1.0, "per_copy": {"peak_copy": 6, "n_copies": 50}}],
               "notes": ["a note"]}
    text = cli.format_result({"run_id": "r", "state": "completed", "summary": summary, "run_dir": "/tmp/r"})
    assert "resolution std/mean = 10% +- 0.7%" in text and "15% of beam energy" in text and "peak in copy 6 of 50" in text
    assert "note: a note" in text

"""Runner behaviour that does not need a Geant4 process."""
import json
import os

from g4spec import runner
from g4spec.runner import parse_g4_log

FATAL_LOG = """
**************************************************************
 Geant4 version Name: geant4-11-04-patch-01 [MT]   (13-March-2026)
**************************************************************

-------- WWWW ------- G4Exception-START -------- WWWW -------
*** G4Exception : GeomVol1002
      issued by : G4PVPlacement::CheckOverlaps()
Overlap with volume already placed !
          Overlap is detected for volume b__0:1
*** This is just a warning message. ***
-------- WWWW -------- G4Exception-END --------- WWWW -------

-------- EEEE ------- G4Exception-START -------- EEEE -------
*** G4Exception : PART70000
      issued by : G4NuclideTable
G4ENSDFSTATEDATA environment variable must be set
*** Fatal Exception *** core dump ***
 **** Track information is not available at this moment
-------- EEEE -------- G4Exception-END --------- EEEE -------

*** G4Exception: Aborting execution ***
"""


def test_parse_g4_log(tmp_path):
    log = tmp_path / "g4.log"
    log.write_text(FATAL_LOG)
    parsed = parse_g4_log(log)
    warning, fatal = parsed["exceptions"]
    assert warning == {"severity": "warning", "code": "GeomVol1002", "origin": "G4PVPlacement::CheckOverlaps()",
                       "message": "Overlap with volume already placed ! Overlap is detected for volume b__0:1"}
    assert fatal["severity"] == "fatal" and fatal["code"] == "PART70000" and fatal["origin"] == "G4NuclideTable"
    assert parsed["tail"][-1] == "*** G4Exception: Aborting execution ***"
    assert parse_g4_log(tmp_path / "missing.log") == {"exceptions": [], "tail": []}


def test_dead_worker_becomes_a_structured_failure(tmp_path):
    """A worker that died mid-run (here: fatal G4Exception) must not leave the run 'running' forever."""
    run_dir = tmp_path / "runs" / "crashed-run-0123456789"
    run_dir.mkdir(parents=True)
    (run_dir / "status.json").write_text(json.dumps({"run_id": run_dir.name, "mode": "run", "state": "running",
                                                     "events_requested": 100, "events_done": 3}))
    (run_dir / "worker.pid").write_text("999999999")          # no such process
    (run_dir / "g4.log").write_text(FATAL_LOG)
    status = runner.status(run_dir.name)
    assert status["state"] == "failed"
    assert status["error"]["code"] == "GEANT4_DATA_MISSING" and "setup-data" in status["error"]["hint"]
    assert status["error"]["geant4_exception"]["code"] == "PART70000"
    assert status["geant4_warnings"][0]["code"] == "GeomVol1002" and status["log_tail"]
    assert json.loads((run_dir / "status.json").read_text())["state"] == "failed"   # persisted


def test_dead_worker_without_a_geant4_exception(tmp_path):
    run_dir = tmp_path / "runs" / "killed-run-0123456789"
    run_dir.mkdir(parents=True)
    (run_dir / "status.json").write_text(json.dumps({"run_id": run_dir.name, "mode": "run", "state": "starting",
                                                     "pid": 999999999}))
    (run_dir / "g4.log").write_text("Segmentation fault\n")
    status = runner.status(run_dir.name)
    assert status["state"] == "failed" and status["error"]["code"] == "WORKER_DIED"


def test_run_whose_worker_has_not_started_yet_is_not_declared_dead(tmp_path):
    """Between creating a run and starting its worker there is no pid; another caller must wait, not fail it."""
    run_dir = tmp_path / "runs" / "fresh-run-0123456789"
    run_dir.mkdir(parents=True)
    (run_dir / "status.json").write_text(json.dumps({"run_id": run_dir.name, "mode": "scan", "state": "starting"}))
    assert runner.status(run_dir.name)["state"] == "starting"
    old = run_dir.stat().st_mtime - 120
    os.utime(run_dir / "status.json", (old, old))                  # ...but not forever
    assert runner.status(run_dir.name)["state"] == "failed"


def test_unknown_run():
    status = runner.status("no-such-run")
    assert status["state"] == "unknown" and status["error"]["code"] == "RUN_NOT_FOUND"
    assert runner.list_runs() == []


def test_invalid_spec_starts_nothing(calo, tmp_path):
    calo["volumes"][1]["position"] = [0, 0, "3 mm"]
    result = runner.start(calo, "scan")
    assert result["state"] == "invalid" and result["issues"][0]["code"] == "VOLUME_OVERLAP"
    assert "nothing was run" in result["message"]
    assert not (tmp_path / "runs").exists()


def test_run_without_sensitive_volumes_is_refused(calo, tmp_path):
    calo["volumes"][1]["sensitive"] = False
    result = runner.start(calo, "run")
    assert result["state"] == "invalid"
    assert "RUN_NO_SENSITIVE" in [i["code"] for i in result["issues"]]


def test_run_ids_are_stable_and_content_addressed(calo):
    from g4spec.spec import load_spec

    spec, _ = load_spec(calo)
    first = runner.run_id_for(spec, "run")
    assert first == runner.run_id_for(spec, "run") and first.startswith("calo-run-")
    assert first != runner.run_id_for(spec, "scan")
    assert first != runner.run_id_for(spec.with_run(seed=2), "run")
    assert first != runner.run_id_for(spec, "run", "extra")


def test_runs_dir_resolution(tmp_path, monkeypatch):
    assert runner.runs_dir() == tmp_path / "runs"                 # from G4SPEC_RUNS_DIR (see conftest)
    assert runner.runs_dir(tmp_path / "x") == tmp_path / "x"
    monkeypatch.delenv("G4SPEC_RUNS_DIR")
    assert runner.runs_dir() == (tmp_path.__class__(os.getcwd()) / "g4spec_runs").resolve()


def test_run_id_cannot_be_a_path(tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "status.json").write_text(json.dumps({"run_id": "x", "state": "completed"}))
    (tmp_path / "runs").mkdir()
    for sneaky in ("../elsewhere", str(outside), "a/b", ""):
        assert runner.status(sneaky)["state"] == "unknown"
        assert runner.cancel(sneaky)["state"] == "unknown"


class _FakeProcess:
    def __init__(self, lines, code):
        self.stdout = iter(line + "\n" for line in lines)
        self._code = code

    def wait(self):
        return self._code


def test_setup_data_explains_a_blocked_download(monkeypatch):
    """The dataset download is the one step that needs the network; a refusal must be explained."""
    lines = ["Downloading data file: https://cern.ch/geant4-data/datasets/G4NDL.4.7.1.tar.gz",
             "urllib.error.URLError: <urlopen error Tunnel connection failed: 403 Forbidden>",
             "ImportError: initialization failed"]
    seen_env = {}

    def fake_popen(cmd, **kwargs):
        seen_env.update(kwargs["env"])
        return _FakeProcess(lines, 1)

    monkeypatch.setattr(runner.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(runner, "data_status", lambda refresh=False: {"available": False, "location": "~/.geant4_pybind"})
    shown = []
    result = runner.setup_data(on_line=shown.append)
    assert seen_env["CI"] == "true"                      # the switch that makes geant4-pybind skip its prompt
    assert result["ok"] is False and "blocked" in result["reason"] and "GEANT4_DATA_DIR" in result["hint"]
    assert shown[0].startswith("Downloading data file")


def test_setup_data_success(monkeypatch):
    monkeypatch.setattr(runner.subprocess, "Popen", lambda cmd, **kw: _FakeProcess(["[####]", "Storing data sets"], 0))
    monkeypatch.setattr(runner, "data_status", lambda refresh=False: {"available": True, "location": "/data",
                                                                     "datasets_present": ["G4EMLOW8.8"]})
    assert runner.setup_data() == {"ok": True, "location": "/data", "datasets_present": ["G4EMLOW8.8"]}


def test_missing_datasets_are_not_cached_as_a_permanent_answer(monkeypatch):
    """A server that started before `g4spec setup-data` must notice the datasets afterwards."""
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(kwargs["env"].get("CI"))
        code = 1 if len(calls) == 1 else 0
        text = "One or more Geant4 datasets were not found." if code else ""
        return type("P", (), {"returncode": code, "stdout": text, "stderr": ""})()

    monkeypatch.setattr(runner, "_DATA_STATUS", None)
    monkeypatch.setattr(runner, "pybind_version", lambda: "0.1.3")
    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    first = runner.data_status()
    assert first["available"] is False and "not installed" in first["reason"] and "setup-data" in first["hint"]
    assert runner.data_status()["available"] is True     # asked again, not served from a stale cache
    runner.data_status()
    assert calls == ["false", "false"]                   # a positive answer is cached; never auto-download


def test_an_incomplete_data_directory_is_noticed_before_a_run(tmp_path, monkeypatch):
    """geant4-pybind does not check GEANT4_DATA_DIR; without this a run would start and abort."""
    data = tmp_path / "g4data"
    (data / "G4EMLOW8.8").mkdir(parents=True)
    monkeypatch.setenv("GEANT4_DATA_DIR", str(data))
    monkeypatch.setattr(runner, "_DATA_STATUS", None)
    monkeypatch.setattr(runner, "pybind_version", lambda: "0.1.3")
    monkeypatch.setattr(runner.subprocess, "run",
                        lambda cmd, **kw: type("P", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    status = runner.data_status()
    assert status["available"] is False
    assert "G4ENSDFSTATE" in status["reason"] and "G4EMLOW" not in status["reason"].split("contain")[1]
    for name in ("G4ENSDFSTATE3.0", "PhotonEvaporation6.1.2", "G4PARTICLEXS4.2"):
        (data / name).mkdir()
    assert runner.data_status()["available"] is True

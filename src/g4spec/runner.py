"""Start, monitor and collect Geant4 runs.

Each run lives in its own directory ``<runs_dir>/<run_id>/`` and is executed by a
separate worker process (:mod:`g4spec._worker`).  The run id is derived from the
normalised spec, the mode and the software versions, so asking for the same run twice
returns the finished result instead of recomputing it.

Typical use::

    from g4spec import runner
    result = runner.run("detector.yaml")            # validate, simulate, wait
    result = runner.scan("detector.yaml")           # transport-only material scan

    started = runner.start("detector.yaml", wait_seconds=30)   # long runs: poll later
    runner.status(started["run_id"])
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
from importlib import metadata
from typing import Any, Callable

from . import __version__
from . import spec as S
from ._worker import atomic_write_json
from .gdml import compile_gdml
from .geometry import WORLD, GeometryModel
from .issues import error
from .validate import validate

__all__ = ["start", "run", "scan", "status", "wait", "cancel", "list_runs", "data_status", "setup_data",
           "geant4_status", "runs_dir", "parse_g4_log"]

ACTIVE = ("starting", "running")
# Dataset folder prefix -> environment variable that can point at it instead.
ESSENTIAL_DATASETS = {"G4ENSDFSTATE": "G4ENSDFSTATEDATA", "G4EMLOW": "G4LEDATA",
                      "PhotonEvaporation": "G4LEVELGAMMADATA", "G4PARTICLEXS": "G4PARTICLEXSDATA"}
_RUN_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")  # a run id is a directory name, never a path
_CHILDREN: dict[str, subprocess.Popen] = {}
CANCEL_FILE = "cancel.request"  # written by cancel(); the worker stops after the current event
_DATA_STATUS: dict[str, Any] | None = None
DATA_HINT = ("Run `g4spec setup-data` once (downloads Geant4's physics datasets from cern.ch: roughly 1 GB, a few GB on disk), or set "
             "GEANT4_DATA_DIR to an existing Geant4 data directory. Validation, GDML export and `g4spec scan` work "
             "without them.")


# Keep the worker out of the parent's console/session so Ctrl-C in the parent does not hit it.
_DETACH: dict[str, Any] = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32"
                           else {"start_new_session": True})


def runs_dir(path: str | os.PathLike | None = None) -> pathlib.Path:
    return pathlib.Path(path or os.environ.get("G4SPEC_RUNS_DIR") or "g4spec_runs").expanduser().resolve()


def pybind_version() -> str | None:
    try:
        return metadata.version("geant4-pybind")
    except metadata.PackageNotFoundError:
        return None


# --------------------------------------------------------------------------- Geant4 data
def data_status(refresh: bool = False) -> dict[str, Any]:
    """Are the Geant4 physics datasets usable?  (Needed for ``run``; not for ``scan``.)"""
    global _DATA_STATUS
    # Only a positive answer is cached: datasets may be installed while a server is running.
    if _DATA_STATUS is not None and not refresh and (_DATA_STATUS.get("available") or _DATA_STATUS.get("pinned")):
        return _DATA_STATUS
    out: dict[str, Any] = {"geant4_pybind": pybind_version()}
    if out["geant4_pybind"] is None:
        out.update(available=False, importable=False, reason="geant4-pybind is not installed",
                   hint="pip install geant4-pybind")
        _DATA_STATUS = out
        return out
    env = os.environ.copy()
    env["CI"] = "false"  # never trigger the binding's automatic download from a status check
    location = env.get("GEANT4_DATA_DIR") or str(pathlib.Path.home() / ".geant4_pybind")
    try:
        proc = subprocess.run([sys.executable, "-c", "import geant4_pybind"], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=300, env=env)
        text = proc.stdout + proc.stderr
        ok = proc.returncode == 0
    except subprocess.TimeoutExpired:
        ok, text = False, "timed out importing geant4_pybind"
    present = sorted(p.name for p in pathlib.Path(location).glob("*") if p.is_dir()) if os.path.isdir(location) else []
    # The library loads (so transport-only scans work) unless the import failed for a reason other than
    # missing datasets, e.g. a DLL blocked by Windows application control or a broken install.
    out.update(available=ok, importable=ok or "datasets were not found" in text, location=location,
               datasets_present=present)
    if ok and env.get("GEANT4_DATA_DIR"):
        # With GEANT4_DATA_DIR set, geant4-pybind trusts it without looking; look for it.
        missing = [prefix for prefix in ESSENTIAL_DATASETS
                   if not any(name.startswith(prefix) for name in present) and not env.get(ESSENTIAL_DATASETS[prefix])]
        if missing:
            out.update(available=False,
                       reason=f"GEANT4_DATA_DIR={location} does not contain the datasets {', '.join(missing)}",
                       hint="Point GEANT4_DATA_DIR at a complete Geant4 data directory (it holds folders such as "
                            "G4EMLOW8.x and G4ENSDFSTATE3.x), or unset it and run `g4spec setup-data`.")
    elif not ok:
        if "datasets were not found" in text:
            out.update(reason="Geant4 physics datasets are not installed", hint=DATA_HINT)
        else:
            out.update(reason="geant4_pybind failed to import: " + (text.strip().splitlines() or ["unknown error"])[-1],
                       hint="Reinstall it with `pip install --force-reinstall geant4-pybind`.")
    _DATA_STATUS = out
    return out


def setup_data(on_line: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Download the Geant4 datasets through geant4-pybind's own downloader (non-interactive)."""
    if pybind_version() is None:
        return {"ok": False, "reason": "geant4-pybind is not installed", "hint": "pip install geant4-pybind"}
    env = os.environ.copy()
    env["CI"] = "true"  # geant4-pybind downloads without prompting when CI=true
    env.pop("GEANT4_DATA_DIR", None)
    proc = subprocess.Popen([sys.executable, "-u", "-c", "import geant4_pybind"], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    tail: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip("\n")
        if "#" in line and set(line.strip()) <= set("#[] \b"):
            continue  # progress bar
        tail = (tail + [line])[-40:]
        if on_line and line.strip():
            on_line(line)
    code = proc.wait()
    state = data_status(refresh=True)
    if code == 0 and state["available"]:
        return {"ok": True, "location": state["location"], "datasets_present": state.get("datasets_present", [])}
    text = "\n".join(tail)
    if re.search(r"403|Forbidden|Tunnel connection failed|proxy", text):
        reason = "the download host (cern.ch/geant4-data) is blocked by this machine's network policy"
    elif re.search(r"URLError|timed out|Temporary failure|Name or service not known|Connection", text):
        reason = "the download host (cern.ch/geant4-data) could not be reached"
    elif "MD5 check failed" in text:
        reason = "a downloaded dataset failed its checksum"
    else:
        reason = "the dataset download did not complete"
    return {"ok": False, "reason": reason, "detail": tail[-6:],
            "hint": "Download on a machine that can reach cern.ch, or point GEANT4_DATA_DIR at an existing Geant4 "
                    "data directory (for example from a conda-forge or system Geant4 installation)."}


def geant4_status() -> dict[str, Any]:
    """Everything ``g4spec doctor`` reports."""
    from .materials import data_meta

    data = data_status()
    return {
        "g4spec": __version__,
        "python": sys.version.split()[0],
        "geant4_pybind": data.get("geant4_pybind"),
        "tables_from": data_meta().get("geant4_version"),
        "can_validate": True,
        "can_compile_gdml": True,
        "can_scan": bool(data.get("importable")),
        "can_run_physics": bool(data.get("available")),
        "data": {k: v for k, v in data.items() if k != "geant4_pybind"},
        "runs_dir": str(runs_dir()),
    }


# --------------------------------------------------------------------------- log parsing
_EXCEPTION_RE = re.compile(
    r"-+ (EEEE|WWWW) -+ G4Exception-START -+ (?:EEEE|WWWW) -+\n(.*?)-+ (?:EEEE|WWWW) -+ G4Exception-END", re.S)


def parse_g4_log(path: pathlib.Path, tail_lines: int = 25) -> dict[str, Any]:
    """Pull structured ``G4Exception`` records and the last lines out of a Geant4 log."""
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return {"exceptions": [], "tail": []}
    exceptions = []
    for kind, body in _EXCEPTION_RE.findall(text):
        code = re.search(r"\*\*\* G4Exception : (\S+)", body)
        origin = re.search(r"issued by : (.+)", body)
        message = []
        for line in body.splitlines():
            if line.startswith("*** G4Exception") or "issued by :" in line:
                continue
            if line.startswith("***") or line.startswith(" ****"):
                break
            if line.strip():
                message.append(line.strip())
        record = {"severity": "fatal" if kind == "EEEE" else "warning", "code": code.group(1) if code else "?",
                  "origin": origin.group(1).strip() if origin else "?", "message": " ".join(message)[:600]}
        if record not in exceptions:
            exceptions.append(record)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return {"exceptions": exceptions[:20], "tail": lines[-tail_lines:]}


def _error_from_log(log: dict[str, Any], default_message: str) -> dict[str, Any]:
    fatal = [e for e in log["exceptions"] if e["severity"] == "fatal"]
    if fatal:
        first = fatal[0]
        text = f"{first['code']} {first['origin']} {first['message']}"
        if re.search(r"DATA|data|ENSDFSTATE|G4EMLOW|environment variable", text):
            return {"code": "GEANT4_DATA_MISSING", "message": f"Geant4 could not find a physics dataset: {first['message']}",
                    "hint": DATA_HINT, "geant4_exception": first}
        return {"code": "GEANT4_FATAL", "message": f"Geant4 stopped with {first['code']} from {first['origin']}: {first['message']}",
                "hint": "See g4.log in the run directory for the full output.", "geant4_exception": first}
    return {"code": "WORKER_DIED", "message": default_message,
            "hint": "See g4.log in the run directory for the full output."}


# --------------------------------------------------------------------------- run bookkeeping
def _slug(name: str) -> str:
    return (re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower() or "run")[:40]


def run_id_for(spec: S.Spec, mode: str, extra: str = "") -> str:
    key = "|".join([spec.spec_hash(), mode, __version__, pybind_version() or "none", extra])
    return f"{_slug(spec.name)}-{mode}-{hashlib.sha256(key.encode()).hexdigest()[:10]}"


def _pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        return _pid_alive_windows(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    try:  # a zombie still answers kill(pid, 0)
        with open(f"/proc/{pid}/stat") as fh:
            return fh.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return True


def _pid_alive_windows(pid: int) -> bool:
    # os.kill(pid, 0) is not a probe on Windows: any signal other than CTRL_C/CTRL_BREAK
    # calls TerminateProcess, so asking whether a worker is alive would kill it.
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ctypes.get_last_error() == 5  # ERROR_ACCESS_DENIED: exists, owned by someone else
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True
        return code.value == 259  # STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def _alive(run_dir: pathlib.Path, run_id: str, recorded_pid: int | None = None) -> bool:
    """Is the worker of this run still going?

    Order of evidence: our own child handle; the pid the worker wrote into its status;
    the pid file written by whoever started it; and, if the worker has not been started
    yet by another process, a short grace period.
    """
    child = _CHILDREN.get(run_id)
    if child is not None:
        if child.poll() is None:
            return True
        _CHILDREN.pop(run_id, None)
        return False
    if recorded_pid is not None:
        return _pid_alive(int(recorded_pid))
    try:
        return _pid_alive(int((run_dir / "worker.pid").read_text().strip()))
    except (OSError, ValueError):
        try:
            return time.time() - (run_dir / "status.json").stat().st_mtime < 30
        except OSError:
            return False


def _read_json(path: pathlib.Path) -> dict | None:
    # On Windows, opening a file at the moment another process replaces it raises PermissionError;
    # retry briefly rather than report a running job as missing.
    for attempt in range(20):
        try:
            return json.loads(path.read_text())
        except PermissionError:
            if sys.platform != "win32" or attempt == 19:
                return None
            time.sleep(0.01)
        except (OSError, ValueError):
            return None
    return None


def status(run_id: str, runs_dir_: str | os.PathLike | None = None, *, with_summary: bool = True) -> dict[str, Any]:
    """Current state of a run.  Finished runs include ``summary`` and key provenance."""
    run_dir = runs_dir(runs_dir_) / run_id
    data = _read_json(run_dir / "status.json") if _RUN_ID_RE.fullmatch(run_id) else None
    if data is None:
        return {"run_id": run_id, "state": "unknown",
                "error": {"code": "RUN_NOT_FOUND", "message": f"no run '{run_id}' in {runs_dir(runs_dir_)}",
                          "hint": "List runs with `g4spec runs`."}}
    data["run_dir"] = str(run_dir)
    if data.get("state") in ACTIVE and not _alive(run_dir, run_id, data.get("pid")):
        time.sleep(0.05)  # the worker may have just written its final status
        latest = _read_json(run_dir / "status.json") or data
        latest["run_dir"] = str(run_dir)
        if latest.get("state") in ACTIVE:
            log = parse_g4_log(run_dir / "g4.log")
            latest["state"] = "failed"
            latest["error"] = _error_from_log(log, "the Geant4 worker process ended without finishing the run")
            atomic_write_json(run_dir / "status.json", {k: v for k, v in latest.items() if k != "run_dir"})
        data = latest
    out: dict[str, Any] = {k: data[k] for k in ("run_id", "mode", "state", "run_dir", "events_requested", "events_done")
                           if k in data}
    if data.get("state") in ACTIVE:
        out["progress"] = {k: data.get(k) for k in ("elapsed_s", "rate_hz", "eta_s") if data.get(k) is not None}
        out["hint"] = "Still running. Ask again later for this run_id."
    if data.get("state") == "failed":
        out["error"] = data.get("error") or {"code": "RUN_FAILED", "message": "the run failed"}
        log = parse_g4_log(run_dir / "g4.log", tail_lines=12)
        out["log_tail"] = log["tail"]
        warnings = [e for e in log["exceptions"] if e["severity"] == "warning"]
        if warnings:
            out["geant4_warnings"] = warnings[:5]
    if data.get("state") in ("completed", "stopped") and with_summary:
        summary = _read_json(run_dir / "summary.json")
        if summary is not None:
            out["summary"] = summary
        prov = _read_json(run_dir / "provenance.json")
        if prov is not None:
            out["provenance"] = {k: prov.get(k) for k in ("spec_sha256", "gdml_sha256", "data_sha256", "seed",
                                                          "events_completed", "physics", "datasets")}
            out["provenance"]["geant4"] = prov.get("versions", {}).get("geant4")
            out["provenance"]["file"] = str(run_dir / "provenance.json")
        validation = _read_json(run_dir / "validation.json")
        if validation and validation.get("n_warnings"):
            out["validation_warnings"] = [i for i in validation["issues"] if i["severity"] == "warning"]
    return out


def wait(run_id: str, timeout: float | None = None, runs_dir_: str | os.PathLike | None = None,
         poll: float = 0.1) -> dict[str, Any]:
    """Block until the run finishes or ``timeout`` seconds pass; returns :func:`status`."""
    deadline = None if timeout is None else time.time() + timeout
    while True:
        current = status(run_id, runs_dir_)
        if current.get("state") not in ACTIVE:
            return current
        if deadline is not None and time.time() >= deadline:
            return current
        time.sleep(poll)
        poll = min(poll * 1.5, 1.0)


def cancel(run_id: str, runs_dir_: str | os.PathLike | None = None) -> dict[str, Any]:
    """Ask a running worker to stop after the current event; completed events are kept."""
    run_dir = runs_dir(runs_dir_) / run_id
    if _RUN_ID_RE.fullmatch(run_id):
        # The worker polls for this file after every event, which works on every OS. On Windows a
        # signal would be a hard TerminateProcess that loses the events already simulated.
        try:
            (run_dir / CANCEL_FILE).write_text("cancel" + chr(10), newline=chr(10))
        except OSError:
            pass
        if sys.platform != "win32":
            try:
                pid = int((run_dir / "worker.pid").read_text().strip())
                if _pid_alive(pid):
                    os.kill(pid, signal.SIGTERM)
            except (OSError, ValueError):
                pass
    return wait(run_id, 20, runs_dir_)


def list_runs(runs_dir_: str | os.PathLike | None = None) -> list[dict[str, Any]]:
    root = runs_dir(runs_dir_)
    out = []
    if root.is_dir():
        for path in sorted(root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if (path / "status.json").exists():
                s = status(path.name, root, with_summary=False)
                job = _read_json(path / "job.json") or {}
                out.append({"run_id": path.name, "state": s.get("state"), "mode": s.get("mode"),
                            "spec_name": job.get("spec_name"), "events_done": s.get("events_done"),
                            "events_requested": s.get("events_requested")})
    return out


# --------------------------------------------------------------------------- starting runs
def _invalid(issues) -> dict[str, Any]:
    errors = [i for i in issues if i.severity == "error"]
    return {"state": "invalid",
            "message": f"The spec has {len(errors)} error(s); nothing was run. Fix them and try again.",
            "issues": [i.to_dict() for i in issues]}


def _scored(spec: S.Spec, model: GeometryModel, mode: str) -> list[dict]:
    names = [WORLD] + [v.name for v in spec.volumes] if mode == "scan" else [v.name for v in spec.volumes if v.sensitive]
    out = []
    for name in names:
        sc = model.scoring(name)
        pl = model.placements[name]
        out.append({"name": name, "depth": sc["depth"], "n_index": sc["n_index"], "grid": list(sc["grid"]),
                    "index_volume": sc["level"], "material": pl.material, "sensitive": pl.sensitive})
    return out


def start(source: Any, mode: str = "run", *, events: int | None = None, seed: int | None = None,
          max_seconds: float | None = None, wait_seconds: float | None = 0, runs_dir_: str | os.PathLike | None = None,
          force: bool = False, cells: bool = True, native_overlap_check: bool = True, allow_overlaps: bool = False,
          probe: dict | None = None) -> dict[str, Any]:
    """Validate a spec and launch a worker.

    ``wait_seconds=0`` returns immediately with ``state: starting``; ``None`` waits for the
    end; a number waits at most that long.  Returns the same structure as :func:`status`,
    or ``state: invalid`` (with issues) / ``state: blocked`` (with an error) when nothing
    could be started.
    """
    if mode not in ("run", "scan", "probe"):
        raise ValueError("mode must be 'run', 'scan' or 'probe'")
    report = validate(source)
    blocking = [i for i in report.errors
                if not (allow_overlaps and i.code in ("VOLUME_OVERLAP", "VOLUME_OUTSIDE_PARENT"))]
    if report.spec is None or blocking:
        return _invalid(report.issues)
    spec = report.spec
    if mode == "scan" and events is None:
        src = spec.source
        spread = src.isotropic or src.angle_sigma > 0 or any(s > 0 for s in src.position_sigma)
        events = min(spec.run.events, 1000) if spread else 1
    if events is not None or seed is not None:
        try:
            spec = spec.with_run(events, seed)
        except Exception as exc:  # pydantic ValidationError on out-of-range overrides
            return _invalid([error("RUN_OVERRIDE_INVALID", "run", f"invalid events/seed override: {exc}")])
    model = GeometryModel(spec)
    scored = _scored(spec, model, mode)
    if mode == "run" and not scored:
        return _invalid(report.issues + [error(
            "RUN_NO_SENSITIVE", "volumes", "no volume is marked sensitive, so the run would record nothing",
            "Add sensitive: true to at least one volume. For a geometry-only check use scan.")])
    if pybind_version() is None:
        return {"state": "blocked", "error": {"code": "GEANT4_NOT_INSTALLED", "message": "geant4-pybind is not installed",
                                              "hint": "pip install geant4-pybind"}}
    data = data_status()
    if not data.get("importable", True):
        return {"state": "blocked", "error": {"code": "GEANT4_IMPORT_FAILED",
                                              "message": data.get("reason", "geant4_pybind failed to import"),
                                              "hint": data.get("hint", "")}}
    if mode == "run":
        if not data["available"]:
            return {"state": "blocked",
                    "error": {"code": "GEANT4_DATA_MISSING", "message": data.get("reason", "Geant4 datasets are missing"),
                              "hint": data.get("hint", DATA_HINT)},
                    "validation": {"ok": True, "n_warnings": len(report.warnings)}}

    extra = json.dumps({"max_seconds": max_seconds, "probe": probe}, sort_keys=True) if (max_seconds or probe) else ""
    run_id = run_id_for(spec, mode, extra)
    root = runs_dir(runs_dir_)
    run_dir = root / run_id

    def existing_result() -> dict[str, Any] | None:
        if not run_dir.exists():
            return None
        existing = status(run_id, root)
        if not force and existing.get("state") == "completed":
            existing["cached"] = True
            return existing
        if existing.get("state") in ACTIVE:
            return wait(run_id, wait_seconds, root) if wait_seconds != 0 else existing
        shutil.rmtree(run_dir, ignore_errors=True)
        return None

    found = existing_result()
    if found is not None:
        return found

    # Build the run directory under a private name and move it into place in one step, so two
    # callers asking for the same run cannot overwrite each other's files.
    root.mkdir(parents=True, exist_ok=True)
    staging = root / f".staging-{run_id}-{os.getpid()}-{uuid.uuid4().hex[:12]}"
    staging.mkdir()
    (staging / "geometry.gdml").write_text(compile_gdml(spec, check=False), newline="\n")
    atomic_write_json(staging / "spec.json", spec.to_dict())
    if isinstance(source, (str, pathlib.Path)):
        try:
            candidate = pathlib.Path(str(source).strip())
            text = candidate.read_text() if "\n" not in str(source) and candidate.is_file() else str(source)
        except OSError:
            text = str(source)
        (staging / "spec.input.txt").write_text(text, newline="\n")
    atomic_write_json(staging / "validation.json", report.to_dict())
    job = {
        "run_id": run_id, "mode": mode, "spec_name": spec.name,
        "spec_sha256": spec.spec_hash(), "geometry_sha256": spec.geometry_hash(),
        "events": spec.run.events, "seed": spec.run.seed, "max_seconds": max_seconds,
        "source": {**spec.source.model_dump(mode="python"),
                   "position": list(spec.source.position), "direction": list(spec.source.direction),
                   "position_sigma": list(spec.source.position_sigma)},
        "physics": {"list": spec.physics.list, "production_cut": spec.physics.production_cut},
        "world_half": [x / 2.0 for x in spec.world.size],
        "scored": scored, "cells": cells, "native_overlap_check": native_overlap_check,
        "allow_overlaps": allow_overlaps, "data": "stub" if mode != "run" else "real",
        "invocation": " ".join(sys.argv),
    }
    if mode == "probe":
        job["probe_volumes"] = [WORLD] + [v.name for v in spec.volumes]
        job["probe_points"] = (probe or {}).get("points", [])
    atomic_write_json(staging / "job.json", job)
    atomic_write_json(staging / "status.json", {"run_id": run_id, "mode": mode, "state": "starting",
                                                 "events_requested": spec.run.events, "events_done": 0})
    if mode != "run":  # transport only: an empty nuclide table is all Geant4 needs
        (staging / "_no_physics_data").mkdir()
        (staging / "_no_physics_data" / "ENSDFSTATE.dat").write_text("")
    try:
        os.rename(staging, run_dir)
    except OSError:  # somebody else created the same run in the meantime: use theirs
        shutil.rmtree(staging, ignore_errors=True)
        found = existing_result()
        if found is not None:
            return found
        return {"state": "blocked", "error": {"code": "RUN_DIR_BUSY", "message": f"could not create {run_dir}",
                                              "hint": "Try again, or remove the directory."}}

    env = os.environ.copy()
    package_root = str(pathlib.Path(__file__).resolve().parent.parent)
    env["PYTHONPATH"] = package_root + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONUNBUFFERED"] = "1"
    env["CI"] = "false"
    if mode != "run":
        env["GEANT4_DATA_DIR"] = str(run_dir / "_no_physics_data")
        env["G4ENSDFSTATEDATA"] = str(run_dir / "_no_physics_data")
    with open(run_dir / "g4.log", "w") as log:
        child = subprocess.Popen([sys.executable, "-m", "g4spec._worker", str(run_dir)], stdin=subprocess.DEVNULL,
                                 stdout=log, stderr=subprocess.STDOUT, env=env, cwd=run_dir, **_DETACH)
    (run_dir / "worker.pid").write_text(str(child.pid))
    _CHILDREN[run_id] = child
    if wait_seconds == 0:
        return status(run_id, root)
    return wait(run_id, wait_seconds, root)


def run(source: Any, **options) -> dict[str, Any]:
    """Full-physics simulation; waits for the result unless ``wait_seconds`` is given."""
    options.setdefault("wait_seconds", None)
    return start(source, "run", **options)


def scan(source: Any, **options) -> dict[str, Any]:
    """Transport-only scan (path length, X0 and interaction lengths per volume)."""
    options.setdefault("wait_seconds", None)
    return start(source, "scan", **options)

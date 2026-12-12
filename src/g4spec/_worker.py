"""Geant4 worker process.  Started by :mod:`g4spec.runner` as::

    python -m g4spec._worker <run_dir>

One process holds one Geant4 run manager, so a crash or a fatal ``G4Exception`` cannot
take the caller down.  Everything Geant4 prints goes to ``g4.log`` (the parent redirects
stdout and stderr); results, status and provenance are written as files in ``run_dir``.

Modes
-----
``run``    full physics; energy deposit per event in each sensitive volume.
``scan``   transport only (geantinos); path length per event in every volume.
``probe``  load the geometry and report what Geant4 built (used by the test-suite).
"""
from __future__ import annotations

import array
import datetime
import hashlib
import json
import math
import os
import pathlib
import platform
import signal
import sys
import time
import traceback

DATASET_VARIABLES = ("G4LEDATA", "G4ENSDFSTATEDATA", "G4LEVELGAMMADATA", "G4PARTICLEXSDATA", "G4NEUTRONHPDATA",
                     "G4RADIOACTIVEDATA", "G4SAIDXSDATA", "G4PIIDATA", "G4REALSURFACEDATA", "G4ABLADATA",
                     "G4INCLDATA", "G4CHANNELINGDATA")
# Variable -> dataset folder prefix (the folder is the prefix followed by its version, e.g. G4EMLOW8.8).
DATASET_FOLDERS = {"G4LEDATA": "G4EMLOW", "G4ENSDFSTATEDATA": "G4ENSDFSTATE", "G4LEVELGAMMADATA": "PhotonEvaporation",
                   "G4PARTICLEXSDATA": "G4PARTICLEXS", "G4NEUTRONHPDATA": "G4NDL", "G4RADIOACTIVEDATA": "RadioactiveDecay",
                   "G4SAIDXSDATA": "G4SAIDDATA", "G4PIIDATA": "G4PII", "G4REALSURFACEDATA": "RealSurface",
                   "G4ABLADATA": "G4ABLA", "G4INCLDATA": "G4INCL", "G4CHANNELINGDATA": "G4CHANNELING"}
_KEEP = []  # Python references to objects Geant4 points at


class WorkerError(Exception):
    def __init__(self, code: str, message: str, hint: str | None = None):
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint


# Dataset folder prefix -> environment variable, as in runner.ESSENTIAL_DATASETS.
_ESSENTIAL_DATASETS = {"G4ENSDFSTATE": "G4ENSDFSTATEDATA", "G4EMLOW": "G4LEDATA",
                       "PhotonEvaporation": "G4LEVELGAMMADATA", "G4PARTICLEXS": "G4PARTICLEXSDATA"}


def _missing_datasets() -> list[str]:
    """Essential datasets Geant4 will not find, looked up the way G4FindDataDir does.

    A dataset is found if its environment variable names an existing directory, or if the data
    directory (GEANT4_DATA_DIR, else geant4-pybind's ~/.geant4_pybind) holds a folder named after it.
    """
    root = pathlib.Path(os.environ.get("GEANT4_DATA_DIR") or pathlib.Path.home() / ".geant4_pybind")
    folders = [d.name for d in root.iterdir() if d.is_dir()] if root.is_dir() else []
    missing = []
    for prefix, var in _ESSENTIAL_DATASETS.items():
        if os.environ.get(var) and os.path.isdir(os.environ[var]):
            continue
        if not any(name.startswith(prefix) for name in folders):
            missing.append(f"{prefix} (${var})")
    return missing


# EM option suffix -> EM constructor, as in G4PhysListFactory.
_EM_OPTIONS = {"_EM0": "G4EmStandardPhysics", "_EMV": "G4EmStandardPhysics_option1",
               "_EMX": "G4EmStandardPhysics_option2", "_EMY": "G4EmStandardPhysics_option3",
               "_EMZ": "G4EmStandardPhysics_option4", "_LIV": "G4EmLivermorePhysics", "_PEN": "G4EmPenelopePhysics",
               "__GS": "G4EmStandardPhysicsGS", "__SS": "G4EmStandardPhysicsSS", "_WVI": "G4EmStandardPhysicsWVI",
               "__LE": "G4EmLowEPPhysics"}
_EM_CONSTRUCTORS = set(_EM_OPTIONS.values())


def _reference_physics_list(g4, name: str):
    """Build a reference physics list, optionally with an EM option suffix.

    G4PhysListFactory cannot be used: geant4-pybind cannot hand the list it returns to the run
    manager ("smart_holder::reset_vptr_deleter_armed_flag() called in an invalid context"). Lists
    constructed from Python can be handed over, so construct the list class directly. For an EM
    option the bindings have no ReplacePhysics, so rebuild the list from fresh instances of its own
    constructors with the EM constructor swapped, which is what the factory does in C++. The
    rebuild is checked constructor by constructor against the original list.
    """
    em = next((suffix for suffix in _EM_OPTIONS if name.endswith(suffix)), None)
    base_name = name[: -len(em)] if em else name
    unsupported = WorkerError(
        "PHYSICS_LIST_UNSUPPORTED", f"the physics list '{name}' cannot be built through geant4-pybind",
        "Use one of the common reference lists, e.g. FTFP_BERT, FTFP_BERT_EMZ, QGSP_BIC_HP, QBBC or Shielding.")
    base_cls = getattr(g4, base_name, None)
    if base_cls is None or not isinstance(base_cls, type):
        raise unsupported
    base = base_cls()
    if em is None:
        return base
    parts = []
    while (part := base.GetPhysics(len(parts))) is not None:
        parts.append((type(part).__name__, part.GetPhysicsName()))
    n_em = sum(cls in _EM_CONSTRUCTORS for cls, _ in parts)
    if n_em != 1:
        raise unsupported
    wanted = [_EM_OPTIONS[em] if cls in _EM_CONSTRUCTORS else cls for cls, _ in parts]

    class Composed(g4.G4VModularPhysicsList):
        def __init__(self):
            super().__init__()
            self.parts = []
            for cls_name in wanted:
                cls = getattr(g4, cls_name, None)
                if cls is None or cls_name == "G4VPhysicsConstructor":
                    raise unsupported
                self.parts.append(cls())
                self.RegisterPhysics(self.parts[-1])

    composed = Composed()
    for (cls_name, physics_name), built in zip(parts, composed.parts):
        if cls_name not in _EM_CONSTRUCTORS and built.GetPhysicsName() != physics_name:
            raise unsupported  # the original constructor was built with arguments the rebuild lacks
    del base
    return composed


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def atomic_write_json(path: pathlib.Path, payload) -> None:
    tmp = path.with_suffix(path.suffix + f".tmp{os.getpid()}")
    with open(tmp, "w", newline="\n") as fh:
        json.dump(payload, fh, indent=1)
        fh.write("\n")
    # On Windows, replacing a file fails with PermissionError while another process has it open,
    # e.g. the parent reading status.json while it polls. Readers hold it for well under a
    # millisecond, so retry for up to about two seconds before giving up.
    for attempt in range(40):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if sys.platform != "win32" or attempt == 39:
                raise
            time.sleep(0.005 * (attempt + 1) if attempt < 10 else 0.05)


class Status:
    def __init__(self, path: pathlib.Path, base: dict):
        self.path = path
        self.data = dict(base)

    def update(self, **fields) -> None:
        self.data.update(fields)
        self.data["updated_at"] = _now()
        atomic_write_json(self.path, self.data)


def _sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# --------------------------------------------------------------------------- recording
class Recorder:
    """Collects per-event scores and writes them out in chunks."""

    def __init__(self, job: dict, run_dir: pathlib.Path):
        import numpy as np

        self.np = np
        self.volumes = job["scored"]
        self.n_events = job["events"]
        self.value_column = "edep_MeV" if job["mode"] == "run" else "path_mm"
        self.write_cells = bool(job.get("cells", True))
        self.cells_path = run_dir / "cells.parquet"
        self.totals = np.zeros((min(self.n_events, 16384), len(self.volumes)))  # grows on demand
        self.profiles = [np.zeros(v["n_index"]) for v in self.volumes]
        self.primaries = array.array("d")
        self.ev, self.vol, self.copy, self.val = array.array("i"), array.array("i"), array.array("i"), array.array("d")
        self.events_done = 0
        self.n_cells = 0
        self.out_of_range = 0
        self.hasher = hashlib.sha256()
        self._writer = None

    def _reserve(self, rows: int) -> None:
        if rows > len(self.totals):
            grown = self.np.zeros((min(max(rows, 2 * len(self.totals)), self.n_events), self.totals.shape[1]))
            grown[:len(self.totals)] = self.totals
            self.totals = grown

    def flush(self) -> None:
        np = self.np
        if not len(self.ev):
            return
        ev = np.frombuffer(self.ev, dtype=np.intc).copy()
        vol = np.frombuffer(self.vol, dtype=np.intc).copy()
        copy = np.frombuffer(self.copy, dtype=np.intc).copy()
        val = np.frombuffer(self.val, dtype=np.float64).copy()
        del self.ev[:], self.vol[:], self.copy[:], self.val[:]
        self._reserve(int(ev.max()) + 1)
        np.add.at(self.totals, (ev, vol), val)
        for i, v in enumerate(self.volumes):
            mask = vol == i
            if mask.any():
                c = copy[mask]
                bad = (c < 0) | (c >= v["n_index"])
                self.out_of_range += int(bad.sum())
                self.profiles[i] += np.bincount(c[~bad], weights=val[mask][~bad], minlength=v["n_index"])
        for a in (ev, vol, copy, val):
            self.hasher.update(a.tobytes())
        self.n_cells += len(ev)
        if self.write_cells:
            import pyarrow as pa
            import pyarrow.parquet as pq

            names = pa.array([v["name"] for v in self.volumes])
            table = pa.table({
                "event": pa.array(ev, type=pa.int32()),
                "volume": pa.DictionaryArray.from_arrays(pa.array(vol, type=pa.int32()), names),
                "copy": pa.array(copy, type=pa.int32()),
                self.value_column: pa.array(val, type=pa.float64()),
            })
            if self._writer is None:
                self._writer = pq.ParquetWriter(self.cells_path, table.schema, compression="zstd")
            self._writer.write_table(table)

    def close(self) -> None:
        self.flush()
        if self._writer is not None:
            self._writer.close()
        elif self.write_cells:  # no deposits at all: still write an empty, well-formed file
            import pyarrow as pa
            import pyarrow.parquet as pq

            names = pa.array([v["name"] for v in self.volumes])
            empty = pa.table({
                "event": pa.array([], type=pa.int32()),
                "volume": pa.DictionaryArray.from_arrays(pa.array([], type=pa.int32()), names),
                "copy": pa.array([], type=pa.int32()),
                self.value_column: pa.array([], type=pa.float64()),
            })
            pq.write_table(empty, self.cells_path, compression="zstd")


def _write_events(recorder: Recorder, job: dict, path: pathlib.Path, n_done: int, extra: dict) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    np = recorder.np
    prim = np.frombuffer(recorder.primaries, dtype=np.float64).reshape(-1, 7)[:n_done]
    totals = recorder.totals[:n_done]
    suffix = "MeV" if job["mode"] == "run" else "mm"
    stem = "edep" if job["mode"] == "run" else "path"
    columns = {
        "event": pa.array(np.arange(n_done), type=pa.int32()),
        "primary_energy_MeV": prim[:, 0],
        "primary_x_mm": prim[:, 1], "primary_y_mm": prim[:, 2], "primary_z_mm": prim[:, 3],
        "primary_dx": prim[:, 4], "primary_dy": prim[:, 5], "primary_dz": prim[:, 6],
        f"{stem}_total_{suffix}": totals.sum(axis=1),
    }
    for i, v in enumerate(recorder.volumes):
        columns[f"{stem}_{v['name']}_{suffix}"] = totals[:, i]
    columns.update(extra)
    pq.write_table(pa.table(columns), path, compression="zstd")
    recorder.hasher.update(np.ascontiguousarray(prim).tobytes())


# --------------------------------------------------------------------------- Geant4 side
def _build(job: dict, run_dir: pathlib.Path, status: Status):
    t_begin = time.perf_counter()
    try:
        import geant4_pybind as g4
    except ImportError as exc:  # also raised when the binding wants to download datasets
        raise WorkerError("GEANT4_IMPORT_FAILED", f"could not import geant4_pybind: {exc}",
                          "Run `g4spec doctor` to see what is missing.") from None
    import numpy as np

    mode = job["mode"]
    src = job["source"]
    engine = g4.MixMaxRng()
    _KEEP.append(engine)
    g4.G4Random.setTheEngine(engine)
    g4.G4Random.setTheSeed(int(job["seed"]))

    class Detector(g4.G4VUserDetectorConstruction):
        def __init__(self):
            super().__init__()
            self.parser = g4.G4GDMLParser()
            self.world = None
            self.collections: list[str] = []

        def Construct(self):
            self.parser.SetStripFlag(False)
            self.parser.SetOverlapCheck(False)
            self.parser.Read(str(run_dir / "geometry.gdml"), False)
            self.world = self.parser.GetWorldVolume()
            return self.world

        def ConstructSDandField(self):
            if mode == "probe":
                return
            manager = g4.G4SDManager.GetSDMpointer()
            for v in job["scored"]:
                lv = self.parser.GetVolume(v["name"])
                if lv is None:
                    raise WorkerError("GDML_VOLUME_MISSING", f"volume '{v['name']}' is not in the compiled GDML")
                detector = g4.G4MultiFunctionalDetector("g4spec_" + v["name"])
                scorer = (g4.G4PSEnergyDeposit("q", int(v["depth"])) if mode == "run"
                          else g4.G4PSTrackLength("q", int(v["depth"])))
                detector.RegisterPrimitive(scorer)
                manager.AddNewDetector(detector)
                lv.SetSensitiveDetector(detector)
                _KEEP.extend([detector, scorer])
                self.collections.append(f"g4spec_{v['name']}/q")
                material = lv.GetMaterial()
                v["material_g4"] = str(material.GetName())
                v["x0_mm"] = float(material.GetRadlen())
                v["lambda_int_mm"] = float(material.GetNuclearInterLength())

    class TransportOnly(g4.G4VModularPhysicsList):
        """Geantinos and transportation: traces geometry, needs no physics data."""

        def ConstructParticle(self):
            g4.G4Geantino.Definition()
            g4.G4ChargedGeantino.Definition()

    recorder = Recorder(job, run_dir) if mode != "probe" else None
    clock = {"loop_start": None, "last": 0.0, "aborted": None, "redrawn": 0}
    stop = {"signal": False}
    cancel_file = os.path.join(str(run_dir), "cancel.request")  # see runner.CANCEL_FILE
    signal.signal(signal.SIGTERM, lambda *_: stop.__setitem__("signal", True))

    class Generator(g4.G4VUserPrimaryGeneratorAction):
        def __init__(self):
            super().__init__()
            name = "geantino" if mode != "run" else src["particle"]
            particle = g4.G4ParticleTable.GetParticleTable().FindParticle(name)
            if particle is None:
                raise WorkerError("PARTICLE_UNKNOWN", f"Geant4 does not define the particle '{name}' in physics list "
                                  f"{job['physics']['list']}", "Use a name such as e-, mu-, gamma, pi+, proton, neutron.")
            self.gun = g4.G4ParticleGun(1)
            self.gun.SetParticleDefinition(particle)
            d = np.asarray(src["direction"], dtype=float)
            self.direction = d / np.linalg.norm(d)
            helper = np.array([1.0, 0.0, 0.0]) if abs(self.direction[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
            self.u = np.cross(self.direction, helper)
            self.u /= np.linalg.norm(self.u)
            self.v = np.cross(self.direction, self.u)

        def GeneratePrimaries(self, event):
            energy = src["energy"]
            if src["energy_sigma"] > 0:
                energy = max(g4.G4RandGauss.shoot(energy, src["energy_sigma"]), 1e-6)
            pos = list(src["position"])
            if any(sigma > 0 for sigma in src["position_sigma"]):
                # A vertex outside the world is undefined behaviour in Geant4: redraw it.
                for _ in range(1000):
                    pos = [g4.G4RandGauss.shoot(src["position"][k], src["position_sigma"][k])
                           if src["position_sigma"][k] > 0 else src["position"][k] for k in range(3)]
                    if all(abs(pos[k]) < job["world_half"][k] for k in range(3)):
                        break
                    clock["redrawn"] += 1
                else:
                    pos = list(src["position"])
            if src["isotropic"]:
                cos_t = 2.0 * g4.G4UniformRand() - 1.0
                phi = 2.0 * math.pi * g4.G4UniformRand()
                sin_t = math.sqrt(max(0.0, 1.0 - cos_t * cos_t))
                d = (sin_t * math.cos(phi), sin_t * math.sin(phi), cos_t)
            elif src["angle_sigma"] > 0:
                a = g4.G4RandGauss.shoot(0.0, src["angle_sigma"])
                b = g4.G4RandGauss.shoot(0.0, src["angle_sigma"])
                vec = self.direction + math.tan(a) * self.u + math.tan(b) * self.v
                vec = vec / np.linalg.norm(vec)
                d = (float(vec[0]), float(vec[1]), float(vec[2]))
            else:
                d = (float(self.direction[0]), float(self.direction[1]), float(self.direction[2]))
            self.gun.SetParticleEnergy(energy)
            self.gun.SetParticlePosition(g4.G4ThreeVector(pos[0], pos[1], pos[2]))
            self.gun.SetParticleMomentumDirection(g4.G4ThreeVector(*d))
            self.gun.GeneratePrimaryVertex(event)
            recorder.primaries.extend((energy, pos[0], pos[1], pos[2], d[0], d[1], d[2]))

    class EventAction(g4.G4UserEventAction):
        def __init__(self):
            super().__init__()
            self.ids = None

        def BeginOfEventAction(self, event):
            if clock["loop_start"] is None:
                clock["loop_start"] = time.perf_counter()

        def EndOfEventAction(self, event):
            if self.ids is None:
                manager = g4.G4SDManager.GetSDMpointer()
                self.ids = [manager.GetCollectionID(name) for name in detector.collections]
            hce = event.GetHCofThisEvent()
            eid = event.GetEventID()
            ev, vol, copy, val = recorder.ev, recorder.vol, recorder.copy, recorder.val
            for index, cid in enumerate(self.ids):
                for key, value in hce.GetHC(cid):
                    ev.append(eid)
                    vol.append(index)
                    copy.append(key)
                    val.append(value)
            recorder.events_done = eid + 1
            if len(ev) > 1_000_000:
                recorder.flush()
            now = time.perf_counter()
            elapsed = now - clock["loop_start"]
            budget = job.get("max_seconds")
            if not stop["signal"] and os.path.exists(cancel_file):
                stop["signal"] = True
            if stop["signal"] or (budget and elapsed > budget and eid + 1 < job["events"]):
                clock["aborted"] = "cancelled" if stop["signal"] else "time_budget"
                run_manager.AbortRun(True)
            if now - clock["last"] > 1.0:
                clock["last"] = now
                done = eid + 1
                rate = done / elapsed if elapsed > 0 else 0.0
                status.update(state="running", events_done=done, elapsed_s=round(elapsed, 2), rate_hz=round(rate, 3),
                              eta_s=round((job["events"] - done) / rate, 1) if rate > 0 else None)

    class Actions(g4.G4VUserActionInitialization):
        def Build(self):
            generator, events = Generator(), EventAction()
            _KEEP.extend([generator, events])
            self.SetUserAction(generator)
            self.SetUserAction(events)

    run_manager = g4.G4RunManagerFactory.CreateRunManager(g4.G4RunManagerType.Serial)
    detector = Detector()
    run_manager.SetUserInitialization(detector)
    ui = g4.G4UImanager.GetUIpointer()
    if mode == "run":
        factory = g4.G4PhysListFactory()
        factory.SetVerbose(0)
        if not factory.IsReferencePhysList(job["physics"]["list"]):
            raise WorkerError("PHYSICS_LIST_UNKNOWN", f"Geant4 has no reference physics list '{job['physics']['list']}'")
        missing = _missing_datasets()
        if missing:
            # Geant4 builds a std::string from the null path of a missing dataset. libstdc++ throws
            # std::logic_error for that, but with MSVC it is an access violation that kills the worker,
            # so look before Geant4 does.
            raise WorkerError(
                "PHYSICS_LIST_FAILED", f"Geant4 could not build the physics list '{job['physics']['list']}': "
                f"datasets not found: {', '.join(missing)}",
                "This usually means a physics dataset is missing or incomplete. Run `g4spec doctor`.")
        try:
            physics = _reference_physics_list(g4, job["physics"]["list"])
        except WorkerError:
            raise
        except Exception as exc:  # noqa: BLE001 - e.g. a std::logic_error when a dataset path is missing
            raise WorkerError(
                "PHYSICS_LIST_FAILED", f"Geant4 could not build the physics list '{job['physics']['list']}': {exc}",
                "This usually means a physics dataset is missing or incomplete. Run `g4spec doctor`.") from None
        physics.SetVerboseLevel(0)
        for command in ("/process/em/verbose 0", "/process/had/verbose 0"):
            ui.ApplyCommand(command)
    else:
        physics = TransportOnly()
    _KEEP.extend([detector, physics, run_manager])
    # Order matters: registering the physics list constructs its particles, and registering the
    # actions builds the generator, which looks its particle up.
    run_manager.SetUserInitialization(physics)
    if mode == "run":
        # Set the cut through Geant4's own UI command. The geant4-pybind binding of
        # G4VUserPhysicsList::SetDefaultCutValue corrupts the list (an access violation when the list
        # is registered or initialized, and GetDefaultCutValue reads garbage), so never call it.
        cut_mm = float(job["physics"]["production_cut"])
        code = ui.ApplyCommand(f"/run/setCut {cut_mm!r} mm")
        if code not in (0, None):  # geant4-pybind returns None (no status) for ApplyCommand
            raise WorkerError("PRODUCTION_CUT_FAILED", f"Geant4 rejected the production cut {cut_mm} mm (UI status {code})")
    if mode != "probe":
        actions = Actions()
        _KEEP.append(actions)
        run_manager.SetUserInitialization(actions)
    run_manager.SetVerboseLevel(0)
    run_manager.Initialize()
    for command in ("/run/verbose 0", "/event/verbose 0", "/tracking/verbose 0"):
        ui.ApplyCommand(command)
    return g4, np, run_manager, detector, recorder, clock, t_begin


def _native_overlaps(world, limit_per_volume: int, resolution: int = 1000) -> dict:
    """Run Geant4's own overlap check on the placements of every logical volume."""
    visited, stack = set(), [world.GetLogicalVolume()]
    overlapping: list[str] = []
    checked = total = 0
    sampled = False
    while stack:
        lv = stack.pop()
        name = str(lv.GetName())
        if name in visited:
            continue
        visited.add(name)
        n = lv.GetNoDaughters()
        stride = max(1, math.ceil(n / limit_per_volume))
        sampled = sampled or stride > 1
        total += n
        for i in range(n):
            pv = lv.GetDaughter(i)
            if i % stride == 0:
                checked += 1
                if pv.CheckOverlaps(resolution, 0.0, False, 1):
                    overlapping.append(str(pv.GetName()))
            child = pv.GetLogicalVolume()
            if str(child.GetName()) not in visited:
                stack.append(child)
    return {"placements": total, "checked": checked, "sampled": sampled,
            "n_overlapping": len(overlapping), "overlapping": overlapping[:50]}


def _versions(g4) -> dict:
    from importlib import metadata

    def version(dist: str) -> str | None:
        try:
            return metadata.version(dist)
        except metadata.PackageNotFoundError:
            return None

    return {
        "geant4": str(g4.G4Version).replace("$Name:", "").replace("$", "").strip(),
        "geant4_version_number": int(g4.G4VERSION_NUMBER),
        "geant4_pybind": version("geant4-pybind"),
        "python": platform.python_version(),
        "numpy": version("numpy"),
        "pyarrow": version("pyarrow"),
        "platform": platform.platform(),
    }


def _datasets(job: dict) -> dict:
    if job.get("data") == "stub":
        return {"mode": "none (transport-only stub: empty nuclide table, no physics data)"}
    # Resolve every dataset the way G4FindDataDir does: its variable if set, else the folder named
    # after it in the data directory. geant4-pybind does not always export the variables to
    # os.environ (it does not on Windows), so reading only the variables can record nothing.
    root = os.environ.get("GEANT4_DATA_DIR") or str(pathlib.Path.home() / ".geant4_pybind")
    folders = sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))) if os.path.isdir(root) else []
    found: dict = {}
    for var, prefix in DATASET_FOLDERS.items():
        if os.environ.get(var):
            found[var] = os.path.basename(os.environ[var].rstrip("/\\"))
        else:
            match = [d for d in folders if d.startswith(prefix) and d[len(prefix):len(prefix) + 1].isdigit()]
            if match:
                found[var] = match[-1]
    if folders:
        found["GEANT4_DATA_DIR"] = folders
    return found


def _run(job: dict, run_dir: pathlib.Path, status: Status) -> None:
    from . import __version__, analysis

    started = _now()
    g4, np, run_manager, detector, recorder, clock, t_begin = _build(job, run_dir, status)
    mode = job["mode"]

    overlaps = None
    if job.get("native_overlap_check", True):
        t0 = time.perf_counter()
        overlaps = _native_overlaps(detector.world, int(job.get("native_overlap_limit", 1500)))
        overlaps["seconds"] = round(time.perf_counter() - t0, 3)
        if overlaps["n_overlapping"] and not job.get("allow_overlaps"):
            names = ", ".join(overlaps["overlapping"][:5])
            raise WorkerError(
                "GEANT4_OVERLAP",
                f"Geant4's overlap check flagged {overlaps['n_overlapping']} placement(s): {names}",
                "g4spec's own check did not catch this; the details are in g4.log. Fix the geometry, or pass "
                "allow_overlaps to run anyway (results near the overlap are then unreliable).")

    if mode == "probe":
        volumes = {}
        for name in job["probe_volumes"]:
            lv = detector.parser.GetVolume(name)
            material = lv.GetMaterial()
            volumes[name] = {
                "solid_volume_mm3": float(lv.GetSolid().GetCubicVolume()),
                "material": str(material.GetName()),
                "density_g_cm3": float(material.GetDensity() / (g4.g / g4.cm3)),
                "x0_mm": float(material.GetRadlen()),
                "lambda_int_mm": float(material.GetNuclearInterLength()),
                "n_daughters": int(lv.GetNoDaughters()),
            }
        located = []
        points = job.get("probe_points") or []
        if points:
            g4.G4GeometryManager.GetInstance().CloseGeometry(True, False)
            navigator = g4.G4Navigator()
            navigator.SetWorldVolume(detector.world)
            for x, y, z in points:
                pv = navigator.LocateGlobalPointAndSetup(g4.G4ThreeVector(x, y, z), None, False, True)
                located.append(None if pv is None else [str(pv.GetLogicalVolume().GetName()), int(pv.GetCopyNo())])
            g4.G4GeometryManager.GetInstance().OpenGeometry()
        atomic_write_json(run_dir / "probe.json", {"volumes": volumes, "located": located, "overlaps": overlaps,
                                                    "versions": _versions(g4)})
        status.update(state="completed", finished_at=_now())
        return

    status.update(state="running", events_done=0, init_s=round(time.perf_counter() - t_begin, 2))
    t_beam = time.perf_counter()
    run_manager.BeamOn(int(job["events"]))
    t_end = time.perf_counter()
    n_done = recorder.events_done
    recorder.close()
    recorder._reserve(n_done)

    volumes = job["scored"]
    totals = recorder.totals[:n_done]
    if mode == "run":
        summary = analysis.summarize_run(volumes, totals, recorder.profiles, job["source"]["energy"], job["source"]["particle"])
        extra = {}
    else:
        summary = analysis.summarize_scan(volumes, totals, recorder.profiles)
        x0 = np.array([v["x0_mm"] for v in volumes])
        lam = np.array([v["lambda_int_mm"] for v in volumes])
        extra = {"x0_total": (totals / x0).sum(axis=1), "lambda_int_total": (totals / lam).sum(axis=1)}
    _write_events(recorder, job, run_dir / "events.parquet", n_done, extra)
    recorder.hasher.update(np.ascontiguousarray(totals).tobytes())

    loop_s = t_end - (clock["loop_start"] or t_end)
    summary.update({
        "run_id": job["run_id"],
        "spec_name": job["spec_name"],
        "events_requested": job["events"],
        "seed": job["seed"],
        "completed": n_done == job["events"],
        "timing": {
            "wall_s": round(t_end - t_begin, 3),
            "init_s": round((clock["loop_start"] or t_end) - t_begin, 3),
            "event_loop_s": round(loop_s, 3),
            "events_per_s": analysis.sig(n_done / loop_s, 4) if loop_s > 0 else None,
        },
    })
    if mode == "run":
        summary["physics"] = dict(job["physics"])
    if clock["aborted"]:
        reason = "the time budget ran out" if clock["aborted"] == "time_budget" else "the run was cancelled"
        summary["notes"].append(f"Stopped after {n_done} of {job['events']} events because {reason}; "
                                "statistics are for the completed events only.")
    if clock["redrawn"]:
        summary["notes"].append(f"{clock['redrawn']} primary vertices fell outside the world because of "
                                "source.position_sigma and were drawn again.")
    if recorder.out_of_range:
        summary["notes"].append(f"{recorder.out_of_range} scores had a copy number outside the expected range and "
                                "were left out of the per-copy profiles.")
    if overlaps is not None:
        summary["geant4_overlap_check"] = {k: overlaps[k] for k in ("placements", "checked", "sampled", "n_overlapping")}
    summary["files"] = ["events.parquet"] + (["cells.parquet"] if recorder.write_cells else [])
    atomic_write_json(run_dir / "summary.json", summary)

    files = {}
    for name in ("spec.json", "geometry.gdml", "events.parquet", "cells.parquet", "summary.json"):
        path = run_dir / name
        if path.exists():
            files[name] = {"sha256": _sha256_file(path), "bytes": path.stat().st_size}
    provenance = {
        "g4spec_version": __version__,
        "run_id": job["run_id"],
        "mode": mode,
        "spec_name": job["spec_name"],
        "spec_sha256": job["spec_sha256"],
        "geometry_sha256": job["geometry_sha256"],
        "gdml_sha256": files.get("geometry.gdml", {}).get("sha256"),
        "data_sha256": recorder.hasher.hexdigest(),
        "seed": job["seed"],
        "events_requested": job["events"],
        "events_completed": n_done,
        "stopped_early": clock["aborted"],
        "physics": dict(job["physics"]) if mode == "run" else {"list": "transport only (geantino)"},
        "random_engine": "MixMaxRng",
        "run_manager": "Serial",
        "versions": _versions(g4),
        "datasets": _datasets(job),
        "started_at": started,
        "finished_at": _now(),
        "wall_seconds": round(t_end - t_begin, 3),
        "invocation": job.get("invocation"),
        "files": files,
    }
    atomic_write_json(run_dir / "provenance.json", provenance)
    status.update(state="completed" if not clock["aborted"] else "stopped", events_done=n_done,
                  elapsed_s=round(t_end - t_beam, 2), finished_at=_now(), eta_s=0)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    run_dir = pathlib.Path(argv[1]).resolve()
    job = json.loads((run_dir / "job.json").read_text())
    status = Status(run_dir / "status.json", {
        "run_id": job["run_id"], "mode": job["mode"], "state": "starting", "pid": os.getpid(),
        "events_requested": job.get("events"), "events_done": 0, "started_at": _now(),
    })
    status.update()
    try:
        _run(job, run_dir, status)
        return 0
    except WorkerError as exc:
        status.update(state="failed", finished_at=_now(),
                      error={"code": exc.code, "message": exc.message, "hint": exc.hint})
        return 1
    except Exception as exc:  # noqa: BLE001 - report anything unexpected in a structured way
        traceback.print_exc()
        cause = exc.__cause__ or exc.__context__
        if isinstance(cause, WorkerError):  # raised inside a Geant4 callback
            status.update(state="failed", finished_at=_now(),
                          error={"code": cause.code, "message": cause.message, "hint": cause.hint})
            return 1
        status.update(state="failed", finished_at=_now(),
                      error={"code": "WORKER_EXCEPTION", "message": f"{type(exc).__name__}: {exc}",
                             "hint": "See g4.log in the run directory for the traceback."})
        return 1
    finally:
        sys.stdout.flush()
        sys.stderr.flush()


if __name__ == "__main__":
    code = main()
    # Skip interpreter teardown: Geant4's static destructors can crash after a clean run.
    os._exit(code)

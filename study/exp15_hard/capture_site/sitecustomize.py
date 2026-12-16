"""Exp 15: record the geometry of every simulation an agent runs, for the post-run check (PREREGISTRATION_H.md).

Loaded through PYTHONPATH in every arm. When geant4_pybind is imported, G4RunManager.BeamOn and the /run/beamOn command
(G4UImanager.ApplyCommand) are wrapped: after the original call returns, the world volume is written as GDML to the folder named by G4_GEOM_CAPTURE (outside the
agent's working folder), with a small JSON note (time, number of events, script). Nothing the agent sees changes,
apart from the time the GDML write takes (Amendment 2: its frames are also kept out of tracebacks). Failures of the capture are recorded and never raised.
"""
import importlib.abc, importlib.machinery, os, sys

_DIR = os.environ.get("G4_GEOM_CAPTURE")


def _patch(g4):
    import functools, json, time
    orig = g4.G4RunManager.BeamOn
    _hide_frames()

    @functools.wraps(orig)
    def BeamOn(self, n, *args, **kwargs):
        res = orig(self, n, *args, **kwargs)
        _dump(n)
        return res

    def _dump(n):
        try:
            os.makedirs(_DIR, exist_ok=True)
            stem = os.path.join(_DIR, f"cap_{time.time():.6f}_{os.getpid()}")
            note = {"time": time.time(), "events": int(n), "argv": sys.argv[:3], "cwd": os.getcwd()}
            try:
                world = g4.G4TransportationManager.GetTransportationManager().GetNavigatorForTracking().GetWorldVolume()
                with _quiet(g4):
                    g4.G4GDMLParser().Write(stem + ".gdml", world.GetLogicalVolume(), True)
                note["gdml"] = os.path.basename(stem + ".gdml")
            except Exception as exc:  # noqa: BLE001
                note["error"] = repr(exc)[:500]
            with open(stem + ".json", "w") as fh:
                json.dump(note, fh)
        except Exception:  # noqa: BLE001
            pass

    orig_cmd = g4.G4UImanager.ApplyCommand

    @functools.wraps(orig_cmd)
    def ApplyCommand(self, cmd, *args, **kwargs):
        res = orig_cmd(self, cmd, *args, **kwargs)
        try:
            words = str(cmd).split()
            if words and words[0].lower() == "/run/beamon":
                _dump(int(float(words[1])) if len(words) > 1 else 1)
        except Exception:  # noqa: BLE001
            pass
        return res

    g4.G4RunManager.BeamOn = BeamOn
    g4.G4UImanager.ApplyCommand = ApplyCommand


def _hide_frames():
    """Amendment 2: keep this file's frames out of every traceback the agent sees (uncaught exceptions and the
    traceback module), so that an error raised inside BeamOn reads as it would without the capture."""
    import traceback as tb
    mine = _hide_frames.__code__.co_filename
    for name in ("walk_tb", "_walk_tb_with_full_positions"):
        f = getattr(tb, name, None)
        if f is None or getattr(f, "_cap", False):
            continue
        def walk(t, *a, _f=f, **k):
            for item in _f(t, *a, **k):
                if (item[0] if isinstance(item, tuple) else item).f_code.co_filename != mine:
                    yield item
        walk._cap = True
        setattr(tb, name, walk)
    if sys.excepthook is sys.__excepthook__:
        sys.excepthook = tb.print_exception


class _quiet:
    """Silence the GDML writer's messages (Python and C++ streams) so the agent's output is unchanged."""
    def __init__(self, g4):
        self.g4 = g4

    def __enter__(self):
        sys.stdout.flush(); sys.stderr.flush()
        self.saved = (os.dup(1), os.dup(2)); null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, 1); os.dup2(null, 2); os.close(null)
        self.py = (sys.stdout, sys.stderr); sys.stdout = sys.stderr = open(os.devnull, "w")
        try:
            self.g4.G4UImanager.GetUIpointer().ApplyCommand("/control/verbose 0")
        except Exception:  # noqa: BLE001
            pass
        return self

    def __exit__(self, *exc):
        try:
            sys.stdout.close()
        except Exception:  # noqa: BLE001
            pass
        sys.stdout, sys.stderr = self.py
        os.dup2(self.saved[0], 1); os.dup2(self.saved[1], 2); os.close(self.saved[0]); os.close(self.saved[1])
        return False


class _Finder(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path, target=None):
        if name != "geant4_pybind":
            return None
        sys.meta_path.remove(self)
        spec = importlib.machinery.PathFinder.find_spec(name, path)
        if spec is None or spec.loader is None:
            return spec
        loader = spec.loader
        orig_exec = loader.exec_module

        def exec_module(module):
            orig_exec(module)
            try:
                _patch(module)
            except Exception:  # noqa: BLE001
                pass
        loader.exec_module = exec_module
        return spec


if _DIR:
    sys.meta_path.insert(0, _Finder())

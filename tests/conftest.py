"""Shared fixtures.

Three tiers of tests:
  * plain tests need only numpy/pydantic and run anywhere;
  * ``geant4`` tests start real Geant4 workers but use transport only, so they need
    geant4-pybind and no physics datasets;
  * ``physics`` tests run showers and need the datasets (`g4spec setup-data`).
Tiers whose requirements are missing are skipped with the reason shown.
"""
import copy
import pathlib

import pytest

from g4spec import runner
from g4spec.spec import parse_text

HERE = pathlib.Path(__file__).parent
ZOO = HERE / "zoo.yaml"


def pytest_collection_modifyitems(config, items):
    installed = runner.pybind_version() is not None
    data = runner.data_status() if installed else {"available": False, "importable": False,
                                                   "reason": "geant4-pybind is not installed"}
    have_g4 = bool(data.get("importable"))
    for item in items:
        if "geant4" in item.keywords and not have_g4:
            item.add_marker(pytest.mark.skip(reason=f"geant4-pybind is unusable: {data.get('reason')}"))
        if "physics" in item.keywords and not data["available"]:
            item.add_marker(pytest.mark.skip(reason=f"Geant4 physics datasets unavailable: {data.get('reason')}"))


@pytest.fixture(autouse=True)
def _runs_dir(tmp_path, monkeypatch):
    """Every test gets its own run directory."""
    monkeypatch.setenv("G4SPEC_RUNS_DIR", str(tmp_path / "runs"))


CALO = """
name: calo
world: {material: G4_AIR, size: [1 m, 1 m, 1 m]}
volumes:
  - name: absorber
    shape: {type: box, size: [20 cm, 20 cm, 2 mm]}
    material: G4_Pb
    position: [0, 0, 1 mm]
    repeat: {count: 50, pitch: 6 mm, axis: z, anchor: first}
  - name: scintillator
    shape: {type: box, size: [20 cm, 20 cm, 4 mm]}
    material: G4_POLYSTYRENE
    position: [0, 0, 4 mm]
    repeat: {count: 50, pitch: 6 mm, axis: z, anchor: first}
    sensitive: true
source: {particle: e-, energy: 1 GeV, position: [0, 0, -10 cm], direction: [0, 0, 1]}
physics: {list: FTFP_BERT}
run: {events: 100, seed: 42}
"""


@pytest.fixture
def calo() -> dict:
    """A valid sampling-calorimeter spec as a fresh dict that tests may modify."""
    return copy.deepcopy(parse_text(CALO))


def world(volumes, size=("4 m", "4 m", "4 m"), **extra) -> dict:
    """Minimal valid spec around a list of volumes."""
    spec = {"name": "t", "world": {"material": "G4_AIR", "size": list(size)}, "volumes": volumes,
            "source": {"particle": "e-", "energy": "1 GeV", "position": [0, 0, "-1.9 m"]}}
    spec.update(extra)
    return spec


def box(name, size, position=(0, 0, 0), material="G4_Fe", **extra) -> dict:
    return {"name": name, "shape": {"type": "box", "size": list(size)}, "material": material,
            "position": list(position), **extra}


def codes(report, severity=None) -> list[str]:
    return [i.code for i in report.issues if severity is None or i.severity == severity]

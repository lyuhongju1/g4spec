#!/usr/bin/env python3
"""Regenerate the static reference tables shipped in ``src/g4spec/data``.

The tables are extracted from the Geant4 build inside ``geant4-pybind`` so that
validation, material search and the pure-Python ray trace work without importing
Geant4.  No physics datasets are needed: the script runs in the same data-free
stub mode that ``g4spec scan`` uses.

Usage:  python tools/gen_tables.py [output_dir]
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile

out_dir = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
                       pathlib.Path(__file__).resolve().parent.parent / "src" / "g4spec" / "data")
out_dir.mkdir(parents=True, exist_ok=True)

# Data-free stub: an empty nuclide table is enough for materials and particle names.
stub = pathlib.Path(tempfile.mkdtemp(prefix="g4spec-stub-"))
(stub / "ENSDFSTATE.dat").write_text("")
os.environ.setdefault("GEANT4_DATA_DIR", str(stub))
os.environ.setdefault("G4ENSDFSTATEDATA", str(stub))

import geant4_pybind as g4  # noqa: E402

g_cm3 = g4.g / g4.cm3
g_cm2 = g4.g / g4.cm2
STATES = {g4.kStateSolid: "solid", g4.kStateLiquid: "liquid", g4.kStateGas: "gas"}

nist = g4.G4NistManager.Instance()
version = g4.G4Version.replace("$Name:", "").replace("$", "").strip()

materials = {}
for name in nist.GetNistMaterialNames():
    name = str(name)
    m = nist.FindOrBuildMaterial(name)
    if m is None:
        continue
    fractions = list(m.GetFractionVector())
    elements = {}
    for i in range(m.GetNumberOfElements()):
        sym = str(m.GetElement(i).GetSymbol())
        elements[sym] = elements.get(sym, 0.0) + float(fractions[i])
    materials[name] = {
        "density_g_cm3": m.GetDensity() / g_cm3,
        "x0_cm": m.GetRadlen() / g4.cm,
        "lambda_int_cm": m.GetNuclearInterLength() / g4.cm,
        "state": STATES.get(m.GetState(), "undefined"),
        "mean_excitation_eV": m.GetIonisation().GetMeanExcitationEnergy() / g4.eV,
        "elements": elements,
    }

elements = {}
for z in range(1, 99):
    el = nist.FindOrBuildElement(z)
    if el is None:
        continue
    sym = str(el.GetSymbol())
    # Single-element reference material: X0 and lambda_int in g/cm2 are density independent.
    ref = nist.FindOrBuildMaterial("G4_" + sym)
    entry = {"z": z, "name": str(el.GetName()), "a_g_mol": el.GetA() / (g4.g / g4.mole)}
    if ref is not None:
        entry["x0_g_cm2"] = ref.GetRadlen() * ref.GetDensity() / g_cm2
        entry["lambda_int_g_cm2"] = ref.GetNuclearInterLength() * ref.GetDensity() / g_cm2
    elements[sym] = entry

factory = g4.G4PhysListFactory()
phys = {
    "reference_lists": [str(s) for s in factory.AvailablePhysLists()],
    "em_options": [str(s) for s in factory.AvailablePhysListsEM() if str(s)],
}

# Particle names: instantiate every particle class the bindings expose.  (Building the table
# through a reference physics list would need the EM datasets.)
particles = {}
for attr in sorted(dir(g4)):
    obj = getattr(g4, attr)
    if not (isinstance(obj, type) and hasattr(obj, "Definition")):
        continue
    try:
        p = obj.Definition()
    except Exception:  # abstract or needs data
        continue
    if p is None or not isinstance(p, g4.G4ParticleDefinition):
        continue
    particles[str(p.GetParticleName())] = {
        "pdg": int(p.GetPDGEncoding()),
        "mass_MeV": p.GetPDGMass() / g4.MeV,
        "charge": p.GetPDGCharge() / g4.eplus,
        "type": str(p.GetParticleType()),
    }

meta = {"geant4_version": version, "geant4_version_number": int(g4.G4VERSION_NUMBER)}
for fname, payload in [("nist_materials.json", materials), ("elements.json", elements),
                       ("physics_lists.json", phys), ("particles.json", particles)]:
    with open(out_dir / fname, "w") as fh:
        json.dump({"_meta": meta, "data": payload}, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"wrote {fname}: {len(payload)} entries")

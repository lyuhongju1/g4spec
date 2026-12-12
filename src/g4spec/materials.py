"""Material tables and custom-material properties, without importing Geant4.

The NIST and element tables in ``g4spec/data`` are extracted from Geant4 itself
(``tools/gen_tables.py``), so densities, radiation lengths and nuclear interaction
lengths here are the values the simulation will use.
"""
from __future__ import annotations

import difflib
import json
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from typing import Any

from .issues import Issue, error, warning

__all__ = ["MaterialInfo", "nist_table", "element_table", "particle_table", "physics_lists",
           "resolve_materials", "search_materials", "suggest_material", "data_meta"]

GAS_THRESHOLD_G_CM3 = 0.01  # Geant4's kGasThreshold


def _load(name: str) -> dict[str, Any]:
    with resources.files("g4spec.data").joinpath(name).open() as fh:
        return json.load(fh)


@lru_cache(maxsize=None)
def nist_table() -> dict[str, dict]:
    return _load("nist_materials.json")["data"]


@lru_cache(maxsize=None)
def element_table() -> dict[str, dict]:
    return _load("elements.json")["data"]


@lru_cache(maxsize=None)
def particle_table() -> dict[str, dict]:
    return _load("particles.json")["data"]


@lru_cache(maxsize=None)
def physics_lists() -> dict[str, list[str]]:
    return _load("physics_lists.json")["data"]


@lru_cache(maxsize=None)
def data_meta() -> dict[str, Any]:
    """Which Geant4 build the shipped tables were extracted from."""
    return _load("nist_materials.json")["_meta"]


@dataclass
class MaterialInfo:
    name: str
    density_g_cm3: float
    x0_cm: float
    lambda_int_cm: float
    state: str
    elements: dict[str, float] = field(default_factory=dict)  # mass fractions
    source: str = "nist"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "density_g_cm3": _round(self.density_g_cm3),
            "x0_cm": _round(self.x0_cm),
            "lambda_int_cm": _round(self.lambda_int_cm),
            "state": self.state,
            "source": self.source,
        }


def _round(x: float, digits: int = 6) -> float:
    return float(f"{x:.{digits}g}")


def _nist_info(name: str) -> MaterialInfo:
    row = nist_table()[name]
    return MaterialInfo(name, row["density_g_cm3"], row["x0_cm"], row["lambda_int_cm"], row["state"],
                        dict(row["elements"]), "nist")


def _properties(elements: dict[str, float], density: float) -> tuple[float, float]:
    """Radiation length and nuclear interaction length (cm) of a mixture.

    Geant4 adds the per-atom contributions of each element, which is the same as a
    mass-fraction-weighted sum of 1/X0 and 1/lambda when both are expressed in g/cm2.
    """
    table = element_table()
    inv_x0 = sum(w / table[sym]["x0_g_cm2"] for sym, w in elements.items())
    inv_lambda = sum(w / table[sym]["lambda_int_g_cm2"] for sym, w in elements.items())
    return 1.0 / (inv_x0 * density), 1.0 / (inv_lambda * density)


# --------------------------------------------------------------------------- suggestions
_ALIASES: dict[str, str] = {
    "vacuum": "G4_Galactic", "air": "G4_AIR", "water": "G4_WATER", "lead": "G4_Pb", "tungsten": "G4_W",
    "iron": "G4_Fe", "steel": "G4_STAINLESS-STEEL", "stainless steel": "G4_STAINLESS-STEEL", "copper": "G4_Cu",
    "aluminium": "G4_Al", "aluminum": "G4_Al", "silicon": "G4_Si", "germanium": "G4_Ge", "uranium": "G4_U",
    "gold": "G4_Au", "silver": "G4_Ag", "titanium": "G4_Ti", "beryllium": "G4_Be", "carbon": "G4_C",
    "graphite": "G4_GRAPHITE", "tin": "G4_Sn", "nickel": "G4_Ni", "zinc": "G4_Zn", "tantalum": "G4_Ta",
    "plastic scintillator": "G4_PLASTIC_SC_VINYLTOLUENE", "scintillator": "G4_PLASTIC_SC_VINYLTOLUENE",
    "polystyrene": "G4_POLYSTYRENE", "polyethylene": "G4_POLYETHYLENE", "pvt": "G4_PLASTIC_SC_VINYLTOLUENE",
    "liquid argon": "G4_lAr", "lar": "G4_lAr", "liquid xenon": "G4_lXe", "lxe": "G4_lXe", "argon": "G4_Ar",
    "xenon": "G4_Xe", "helium": "G4_He", "hydrogen": "G4_H", "liquid hydrogen": "G4_lH2", "nitrogen": "G4_N",
    "liquid nitrogen": "G4_lN2", "oxygen": "G4_O", "co2": "G4_CARBON_DIOXIDE", "methane": "G4_METHANE",
    "lead tungstate": "G4_PbWO4", "pbwo4": "G4_PbWO4", "pwo": "G4_PbWO4", "bgo": "G4_BGO",
    "csi": "G4_CESIUM_IODIDE", "cesium iodide": "G4_CESIUM_IODIDE", "nai": "G4_SODIUM_IODIDE",
    "sodium iodide": "G4_SODIUM_IODIDE", "baf2": "G4_BARIUM_FLUORIDE", "lead glass": "G4_GLASS_LEAD",
    "glass": "G4_Pyrex_Glass", "quartz": "G4_SILICON_DIOXIDE", "sio2": "G4_SILICON_DIOXIDE",
    "fused silica": "G4_SILICON_DIOXIDE", "kapton": "G4_KAPTON", "mylar": "G4_MYLAR", "teflon": "G4_TEFLON",
    "concrete": "G4_CONCRETE", "brass": "G4_BRASS", "bronze": "G4_BRONZE", "plexiglass": "G4_PLEXIGLASS",
    "pmma": "G4_PLEXIGLASS", "acrylic": "G4_PLEXIGLASS", "lucite": "G4_LUCITE", "nylon": "G4_NYLON-6-6",
    "paraffin": "G4_PARAFFIN", "bone": "G4_BONE_COMPACT_ICRU", "tissue": "G4_TISSUE_SOFT_ICRP",
    "aluminium oxide": "G4_ALUMINUM_OXIDE", "alumina": "G4_ALUMINUM_OXIDE", "sapphire": "G4_ALUMINUM_OXIDE",
    "lif": "G4_LITHIUM_FLUORIDE", "gaas": "G4_GALLIUM_ARSENIDE", "cdte": "G4_CADMIUM_TELLURIDE",
    "diamond": "G4_C", "polypropylene": "G4_POLYPROPYLENE", "pvc": "G4_POLYVINYL_CHLORIDE",
    "polycarbonate": "G4_POLYCARBONATE", "rubber": "G4_RUBBER_NATURAL", "mercury": "G4_Hg", "platinum": "G4_Pt",
    "molybdenum": "G4_Mo", "niobium": "G4_Nb", "cobalt": "G4_Co", "chromium": "G4_Cr", "magnesium": "G4_Mg",
    "lithium": "G4_Li", "boron": "G4_B", "neon": "G4_Ne", "krypton": "G4_Kr", "bismuth": "G4_Bi",
    "cadmium": "G4_Cd", "gadolinium": "G4_Gd", "indium": "G4_In", "zirconium": "G4_Zr",
}
_NOT_IN_NIST = {
    "lyso": "LYSO is not a NIST material. Define it under 'materials', e.g. "
            "LYSO: {density: '7.1 g/cm3', composition: {Lu: 0.7145, Y: 0.0403, Si: 0.0637, O: 0.1815}}.",
    "g10": "G10 is not a NIST material. Define it under 'materials', e.g. "
           "G10: {density: '1.7 g/cm3', composition: {Si: 0.2805, O: 0.3954, C: 0.2594, H: 0.0647}}.",
    "fr4": "FR4 is not a NIST material. Define it under 'materials', e.g. "
           "FR4: {density: '1.85 g/cm3', composition: {Si: 0.2805, O: 0.3954, C: 0.2594, H: 0.0647}}.",
    "labr3": "LaBr3 is not a NIST material. Define it under 'materials', e.g. "
             "LaBr3: {density: '5.08 g/cm3', formula: {La: 1, Br: 3}}.",
    "carbon fiber": "Carbon fibre is not a NIST material. Define it under 'materials', e.g. "
                    "CarbonFibre: {density: '1.6 g/cm3', composition: {C: 1.0}}.",
}


def suggest_material(name: str, custom: tuple[str, ...] = ()) -> tuple[list[str], str | None]:
    """Likely intended material names for an unknown ``name``, and an optional note."""
    table = nist_table()
    key = name.strip().lower().replace("_", " ")
    if key.startswith("g4 "):
        key = key[3:]
    note = _NOT_IN_NIST.get(key.replace("-", " ")) or _NOT_IN_NIST.get(key)
    candidates: list[str] = []
    if key in _ALIASES:
        candidates.append(_ALIASES[key])
    by_lower = {n.lower(): n for n in list(table) + list(custom)}
    for probe in (name.lower(), "g4_" + name.lower(), "g4_" + key.replace(" ", "_")):
        if probe in by_lower:
            candidates.append(by_lower[probe])
    if name in element_table() and "G4_" + name in table:
        candidates.append("G4_" + name)
    if not candidates:  # nothing exact: fall back to fuzzy matches
        pool = list(table) + list(custom)
        candidates += difflib.get_close_matches(name, pool, n=3, cutoff=0.7)
        candidates += difflib.get_close_matches("G4_" + name.upper(), pool, n=2, cutoff=0.75)
    unique = list(dict.fromkeys(candidates))
    return unique[:4], note


def search_materials(query: str, limit: int = 15) -> list[dict[str, Any]]:
    """Find NIST materials by name, alias or keyword.  ``query=''`` lists the first ``limit``."""
    table = nist_table()
    q = query.strip().lower()
    scored: list[tuple[int, str]] = []
    alias_hit = _ALIASES.get(q.replace("_", " "))
    words = [w for w in q.replace("_", " ").replace("-", " ").split() if w]
    for name in table:
        lower = name.lower()
        plain = lower.replace("g4_", "").replace("_", " ").replace("-", " ")
        if name == alias_hit:
            score = 0
        elif lower == q or plain == q or lower == "g4_" + q:
            score = 1
        elif plain.startswith(q) or lower.startswith(q):
            score = 2
        elif q and q in lower:
            score = 3
        elif words and all(w in plain for w in words):
            score = 4
        elif not q:
            score = 5
        else:
            continue
        scored.append((score, name))
    for alias, target in _ALIASES.items():  # partial alias matches, e.g. "scint"
        if q and q in alias and target in table and all(target != n for _, n in scored):
            scored.append((4, target))
    scored.sort(key=lambda t: (t[0], len(t[1]), t[1]))
    return [_nist_info(name).to_dict() for _, name in scored[:limit]]


# --------------------------------------------------------------------------- resolution
def resolve_materials(spec) -> tuple[dict[str, MaterialInfo], list[Issue]]:
    """Resolve every material the spec uses.  Returns ``(name -> MaterialInfo, issues)``."""
    issues: list[Issue] = []
    table, elements = nist_table(), element_table()
    resolved: dict[str, MaterialInfo] = {}
    custom = spec.materials
    in_progress: set[str] = set()

    for name in custom:
        path = f"materials.{name}"
        if name in table or name.startswith("G4_"):
            issues.append(error("MATERIAL_NAME_RESERVED", path,
                                f"custom material '{name}' uses the reserved NIST prefix 'G4_'",
                                "Pick another name; G4_* names always refer to Geant4's built-in NIST materials."))
        elif name in elements:
            issues.append(error("MATERIAL_NAME_RESERVED", path,
                                f"custom material '{name}' has the same name as the element {name}",
                                f"Pick another name, or use the NIST material G4_{name} directly."))
        elif not name.replace("_", "").isalnum() or not name[0].isalpha():
            issues.append(error("MATERIAL_NAME_INVALID", path, f"material name '{name}' is not allowed",
                                "Names start with a letter and contain only letters, digits and underscores."))

    def expand(name: str, path: str) -> MaterialInfo | None:
        if name in resolved:
            return resolved[name]
        if name in custom:
            if name in in_progress:
                issues.append(error("MATERIAL_CYCLE", f"materials.{name}",
                                    f"material '{name}' is defined in terms of itself"))
                return None
            in_progress.add(name)
            definition = custom[name]
            mass: dict[str, float] = {}
            ok = True
            if definition.formula is not None:
                total = 0.0
                for sym, n in definition.formula.items():
                    if sym not in elements:
                        ok = False
                        issues.append(error(
                            "MATERIAL_ELEMENT_UNKNOWN", f"materials.{name}.formula.{sym}",
                            f"'{sym}' is not an element symbol",
                            "formula takes element symbols such as H, C, O, Si, Pb. For a mixture of materials use 'composition'."))
                    else:
                        total += n * elements[sym]["a_g_mol"]
                if ok:
                    mass = {sym: n * elements[sym]["a_g_mol"] / total for sym, n in definition.formula.items()}
            else:
                for key, fraction in definition.composition.items():
                    if key in elements:
                        mass[key] = mass.get(key, 0.0) + fraction
                        continue
                    part = expand(key, f"materials.{name}.composition.{key}") if (key in custom or key in table) else None
                    if part is None:
                        ok = False
                        if key not in in_progress:
                            options, note = suggest_material(key, tuple(custom))
                            hint = note or ((f"Did you mean {' or '.join(repr(o) for o in options)}? " if options else "")
                                            + "Keys are element symbols (Pb) or material names (G4_POLYSTYRENE).")
                            issues.append(error("MATERIAL_COMPONENT_UNKNOWN", f"materials.{name}.composition.{key}",
                                                f"'{key}' is neither an element symbol nor a known material", hint))
                        continue
                    for sym, w in part.elements.items():
                        mass[sym] = mass.get(sym, 0.0) + fraction * w
                total = sum(mass.values())
                if ok and total > 0:
                    mass = {sym: w / total for sym, w in mass.items()}
            in_progress.discard(name)
            if not ok:
                return None
            x0, lam = _properties(mass, definition.density)
            state = definition.state or ("gas" if definition.density <= GAS_THRESHOLD_G_CM3 else "solid")
            info = MaterialInfo(name, definition.density, x0, lam, state, mass, "custom")
            resolved[name] = info
            if definition.density > 25.0:
                issues.append(warning("MATERIAL_DENSITY_SUSPECT", f"materials.{name}.density",
                                      f"density {definition.density:g} g/cm3 is higher than any ordinary material (osmium is 22.6)",
                                      "Check the unit: g/cm3, mg/cm3 and kg/m3 are accepted."))
            if definition.state in ("solid", "liquid") and definition.density < 0.01:
                issues.append(warning("MATERIAL_DENSITY_SUSPECT", f"materials.{name}.density",
                                      f"density {definition.density:g} g/cm3 is very low for a {definition.state}",
                                      "Check the unit: 1 kg/m3 is 0.001 g/cm3."))
            return info
        if name in table:
            resolved[name] = _nist_info(name)
            return resolved[name]
        options, note = suggest_material(name, tuple(custom))
        hint = note or ((f"Did you mean {' or '.join(repr(o) for o in options)}? " if options else "")
                        + "Search with `g4spec materials <keyword>`, or define it under 'materials'.")
        issues.append(error("MATERIAL_UNKNOWN", path, f"unknown material '{name}'", hint, suggestions=options))
        return None

    for name in custom:
        expand(name, f"materials.{name}")
    expand(spec.world.material, "world.material")
    for i, volume in enumerate(spec.volumes):
        expand(volume.material, f"volumes[{i}].material")
    return resolved, issues

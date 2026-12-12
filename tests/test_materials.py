import pytest

from g4spec.materials import nist_table, resolve_materials, search_materials, suggest_material
from g4spec.spec import load_spec


def resolve(calo, materials=None, material=None):
    if materials:
        calo["materials"] = materials
    if material:
        calo["volumes"][0]["material"] = material
    spec, issues = load_spec(calo)
    assert spec is not None, issues
    return resolve_materials(spec)


def test_nist_table_is_complete():
    table = nist_table()
    assert len(table) == 309
    assert table["G4_Pb"]["density_g_cm3"] == pytest.approx(11.35)
    assert table["G4_Pb"]["x0_cm"] == pytest.approx(0.5613, rel=1e-3)        # PDG: 0.5612 cm
    assert table["G4_Si"]["x0_cm"] == pytest.approx(9.37, rel=1e-3)          # PDG: 9.370 cm
    assert table["G4_PbWO4"]["x0_cm"] == pytest.approx(0.8903, rel=5e-3)     # PDG: 0.8903 cm
    assert table["G4_Fe"]["lambda_int_cm"] == pytest.approx(16.8, rel=0.03)  # PDG: 16.77 cm


def test_custom_material_properties_match_geant4(calo):
    # Reference values printed by Geant4 11.4 for the same definitions (via GDML).
    mats, issues = resolve(calo, {
        "Mix": {"density": "5 g/cm3", "composition": {"Pb": 0.6, "G4_POLYSTYRENE": 0.4}},
        "Water2": {"density": "1 g/cm3", "formula": {"H": 2, "O": 1}},
    })
    assert not issues
    assert mats["Mix"].x0_cm == pytest.approx(1.9356878102894274, rel=1e-12)
    assert mats["Mix"].lambda_int_cm == pytest.approx(23.849804487577842, rel=1e-12)
    assert mats["Water2"].x0_cm == pytest.approx(36.08297746402232, rel=1e-12)
    assert mats["Water2"].x0_cm == pytest.approx(nist_table()["G4_WATER"]["x0_cm"], rel=1e-12)


@pytest.mark.parametrize("name, expected", [
    ("lead", "G4_Pb"), ("air", "G4_AIR"), ("g4_pb", "G4_Pb"), ("G4_PBWO4", "G4_PbWO4"), ("Si", "G4_Si"),
    ("vacuum", "G4_Galactic"), ("tungsten", "G4_W"), ("G4_Lead", "G4_Pb"),
])
def test_unknown_material_suggestions(calo, name, expected):
    _, issues = resolve(calo, material=name)
    assert [i.code for i in issues] == ["MATERIAL_UNKNOWN"]
    assert expected in issues[0].hint and issues[0].path == "volumes[0].material"


def test_non_nist_material_gets_a_recipe(calo):
    _, issues = resolve(calo, material="LYSO")
    assert "composition" in issues[0].hint and "7.1 g/cm3" in issues[0].hint


def test_custom_material_errors(calo):
    _, issues = resolve(calo, {
        "Bad": {"density": "2 g/cm3", "composition": {"Unobtainium": 1.0}},
        "Loop": {"density": "2 g/cm3", "composition": {"Loop": 1.0}},
        "Heavy": {"density": "7100 g/cm3", "formula": {"Lu": 2, "Si": 1, "O": 5}},
        "G4_Mine": {"density": "2 g/cm3", "formula": {"C": 1}},
        "Xy": {"density": "2 g/cm3", "formula": {"Xy": 1}},
    })
    found = {(i.code, i.path) for i in issues}
    assert ("MATERIAL_COMPONENT_UNKNOWN", "materials.Bad.composition.Unobtainium") in found
    assert ("MATERIAL_CYCLE", "materials.Loop") in found
    assert ("MATERIAL_DENSITY_SUSPECT", "materials.Heavy.density") in found
    assert ("MATERIAL_NAME_RESERVED", "materials.G4_Mine") in found
    assert ("MATERIAL_ELEMENT_UNKNOWN", "materials.Xy.formula.Xy") in found


@pytest.mark.parametrize("query, expected", [
    ("lead", "G4_Pb"), ("scint", "G4_PLASTIC_SC_VINYLTOLUENE"), ("PbWO4", "G4_PbWO4"), ("liquid argon", "G4_lAr"),
    ("steel", "G4_STAINLESS-STEEL"), ("silicon dioxide", "G4_SILICON_DIOXIDE"), ("G4_Cu", "G4_Cu"),
])
def test_search(query, expected):
    assert search_materials(query, 5)[0]["name"] == expected


def test_search_empty_and_limit():
    assert len(search_materials("", 7)) == 7
    assert search_materials("definitely-not-a-material") == []
    assert suggest_material("zzzz")[0] == []

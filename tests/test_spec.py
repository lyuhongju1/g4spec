import json

import pytest

from g4spec import spec as S
from g4spec.spec import load_spec

from conftest import CALO


def errors(source):
    spec, issues = load_spec(source)
    assert spec is None
    return {(i.code, i.path): i for i in issues}


def test_loads_yaml_json_dict_and_path(tmp_path, calo):
    from_yaml, _ = load_spec(CALO)
    from_dict, _ = load_spec(calo)
    from_json, _ = load_spec(json.dumps(calo))
    path = tmp_path / "calo.yaml"
    path.write_text(CALO)
    from_path, _ = load_spec(path)
    from_str_path, _ = load_spec(str(path))
    hashes = {s.spec_hash() for s in (from_yaml, from_dict, from_json, from_path, from_str_path)}
    assert len(hashes) == 1


def test_quantities_are_stored_in_base_units(calo):
    spec, _ = load_spec(calo)
    assert spec.volumes[0].shape.size == (200.0, 200.0, 2.0)
    assert spec.source.energy == 1000.0
    assert spec.physics.production_cut == 0.7  # Geant4's default


def test_hash_ignores_unit_spelling_and_key_order(calo):
    a, _ = load_spec(calo)
    calo["volumes"][0]["shape"]["size"] = ["200 mm", "0.2 m", "0.2 cm"]
    calo["source"]["energy"] = "1000 MeV"
    b, _ = load_spec(dict(reversed(list(calo.items()))))
    assert a.spec_hash() == b.spec_hash()


def test_hash_changes_with_physics_content(calo):
    a, _ = load_spec(calo)
    calo["volumes"][0]["shape"]["size"][2] = "2.1 mm"
    b, _ = load_spec(calo)
    assert a.spec_hash() != b.spec_hash() and a.geometry_hash() != b.geometry_hash()
    c = a.with_run(seed=7)
    assert c.spec_hash() != a.spec_hash() and c.geometry_hash() == a.geometry_hash()


def test_normalised_form_round_trips(calo):
    a, _ = load_spec(calo)
    b, issues = load_spec(a.to_dict())
    assert not issues and a.spec_hash() == b.spec_hash()


def test_repeat_line_and_grid_forms_are_equivalent(calo):
    calo["volumes"][0]["repeat"] = {"count": 50, "pitch": "6 mm", "axis": "z", "anchor": "first"}
    a, _ = load_spec(calo)
    calo["volumes"][0]["repeat"] = {"count": [1, 1, 50], "pitch": [0, 0, "6 mm"], "anchor": "first"}
    b, _ = load_spec(calo)
    assert a.spec_hash() == b.spec_hash()
    assert a.volumes[0].repeat.n_copies == 50


def test_schema_errors_carry_path_and_hint(calo):
    calo["world"]["size"] = [1000, "1 m"]                      # bare number, and only two values
    calo["volumes"][0]["shape"] = {"type": "cylinder", "radius": "5 cm"}
    calo["volumes"][1]["shape"] = {"type": "tube", "radius": "5 cm", "hz": "3 cm", "length": "10 gev"}
    calo["volumes"][1]["positon"] = [0, 0, 0]
    calo["source"]["energy"] = 1000
    calo["run"]["events"] = 0
    found = errors(calo)
    assert ("SPEC_UNIT_MISSING", "world.size[0]") in found
    assert ("SPEC_MISSING", "world.size") in found
    assert "tube" in found[("SPEC_UNION_TAG_INVALID", "volumes[0].shape")].hint
    assert "rmax" in found[("SPEC_EXTRA_FORBIDDEN", "volumes[1].shape.radius")].hint
    assert "full length" in found[("SPEC_EXTRA_FORBIDDEN", "volumes[1].shape.hz")].hint
    assert "position" in found[("SPEC_EXTRA_FORBIDDEN", "volumes[1].positon")].hint
    assert ("SPEC_UNIT_WRONG_DIMENSION", "volumes[1].shape.length") in found
    assert "1000 MeV" in found[("SPEC_UNIT_MISSING", "source.energy")].hint
    assert ("SPEC_GREATER_THAN_EQUAL", "run.events") in found


@pytest.mark.parametrize("repeat, code", [
    ({"count": 5, "pitch": "1 cm"}, "SPEC_REPEAT_AXIS_MISSING"),
    ({"count": [2, 1, 1], "pitch": [0, 0, 0]}, "SPEC_REPEAT_PITCH_ZERO"),
    ({"count": [0, 1, 1], "pitch": ["1 cm", 0, 0]}, "SPEC_REPEAT_COUNT_INVALID"),
    ({"count": [2, 1, 1], "pitch": ["1 cm", 0, 0], "axis": "x"}, "SPEC_REPEAT_SHAPE_MISMATCH"),
])
def test_repeat_errors(calo, repeat, code):
    calo["volumes"][0]["repeat"] = repeat
    assert any(c == code for c, _ in errors(calo))


@pytest.mark.parametrize("shape", [
    {"type": "box", "size": ["1 cm", "1 cm", "-1 cm"]},
    {"type": "tube", "rmax": "1 cm", "rmin": "2 cm", "length": "1 cm"},
    {"type": "tube", "rmax": "1 cm", "length": "1 cm", "phi_delta": "400 deg"},
    {"type": "sphere", "rmax": "1 cm", "rmin": "1 cm"},
    {"type": "cone", "rmax1": 0, "rmax2": 0, "length": "1 cm"},
    {"type": "cone", "rmax1": "1 cm", "rmax2": "1 cm", "rmin1": "2 cm", "length": "1 cm"},
    {"type": "trd", "x1": 0, "x2": 0, "y1": "1 cm", "y2": "1 cm", "length": "1 cm"},
])
def test_impossible_shapes_are_rejected(calo, shape):
    calo["volumes"][0]["shape"] = shape
    assert errors(calo)


@pytest.mark.parametrize("text, code", [
    ("a: [1, 2", "SPEC_SYNTAX"),
    ("- 1\n- 2", "SPEC_NOT_A_MAPPING"),
    ("a: 1\na: 2\n", "SPEC_SYNTAX"),            # duplicate keys are refused, not silently merged
    ("/no/such/file.yaml", "SPEC_FILE_UNREADABLE"),
])
def test_document_level_errors(text, code):
    spec, issues = load_spec(text)
    assert spec is None and issues[0].code == code


def test_material_definition_must_be_unambiguous(calo):
    calo["materials"] = {"A": {"density": "1 g/cm3"},
                         "B": {"density": "1 g/cm3", "composition": {"H": 0.5, "O": 0.4}},
                         "C": {"density": "1 g/cm3", "formula": {"H": 2}, "composition": {"H": 1.0}}}
    found = errors(calo)
    assert ("SPEC_MATERIAL_DEFINITION_INVALID", "materials.A") in found
    assert ("SPEC_MATERIAL_FRACTIONS_SUM", "materials.B") in found
    assert ("SPEC_MATERIAL_DEFINITION_INVALID", "materials.C") in found


def test_json_schema_is_exported():
    schema = S.json_schema()
    assert schema["properties"]["world"] and "Volume" in schema["$defs"]
    length = schema["$defs"]["Box"]["properties"]["size"]["prefixItems"][0]
    assert length["type"] == "string" and "cm" in length["description"]

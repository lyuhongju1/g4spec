import time

import pytest

from g4spec.validate import validate

from conftest import ZOO, box, codes, world


def issue(report, code):
    found = [i for i in report.issues if i.code == code]
    assert found, f"{code} not in {codes(report)}"
    return found[0]


def test_valid_calorimeter_summary(calo):
    report = validate(calo)
    assert report.ok and not report.issues
    s = report.summary
    absorber, scint = s["volumes"]
    assert absorber["copies"] == 50 and absorber["bounds_mm"] == {"min": [-100, -100, 0], "max": [100, 100, 296]}
    assert absorber["mass_kg"] == pytest.approx(50 * 20 * 20 * 0.2 * 11.35e-3, rel=1e-5)   # 45.4 kg of lead
    assert scint["sensitive"] and scint["scoring"] == {"index_volume": "scintillator", "n_index": 50, "depth": 0, "grid": [1, 1, 50]}
    beam = s["beam_axis"]
    assert beam["path_mm"] == 600 and beam["first_sensitive_at_mm"] == 102
    assert beam["total_x0"] == pytest.approx(100 / 5.6125 + 200 / 413.1 + 300 / 303921, rel=2e-3)
    by = {r["volume"]: r for r in beam["by_volume"]}
    assert by["absorber"]["crossings"] == 50 and by["absorber"]["length_mm"] == 100


def test_zoo_is_valid():
    report = validate(ZOO)
    assert report.ok
    assert set(codes(report)) == {"SCORING_MULTI_LEVEL", "PRODUCTION_CUT_COARSE", "SOURCE_SPREAD_OUTSIDE_WORLD"}


def test_stack_too_long_for_the_world(calo):
    for v in calo["volumes"]:
        v["repeat"]["count"] = 400
    report = validate(calo)
    err = issue(report, "VOLUME_OUTSIDE_PARENT")
    assert err.path == "volumes[0]" and "+z" in err.message
    # copy k ends at z = 2 + 6k mm; the world ends at 500 mm, so copies 0..83 fit
    assert err.data["copies_affected"] == 316 and "84 of the 400 copies fit" in err.hint
    assert not report.ok and "beam_axis" not in report.summary


def test_touching_is_fine_but_a_micron_overlap_is_not():
    a = box("a", ["10 cm"] * 3)
    assert validate(world([a, box("b", ["10 cm"] * 3, [0, 0, "100 mm"])])).ok
    report = validate(world([a, box("b", ["10 cm"] * 3, [0, 0, "99.999 mm"])]))
    err = issue(report, "VOLUME_OVERLAP")
    assert err.data["overlap_mm"] == pytest.approx(0.001) and "along z" in err.message and "+0.001 mm in z" in err.hint


def test_layers_shifted_into_each_other(calo):
    calo["volumes"][1]["position"] = [0, 0, "3 mm"]
    err = issue(validate(calo), "VOLUME_OVERLAP")
    assert err.data["pairs"] == 50 and err.data["overlap_mm"] == pytest.approx(1.0)   # each layer with its own absorber


def test_pitch_smaller_than_the_volume(calo):
    calo["volumes"] = [calo["volumes"][0]]
    calo["volumes"][0]["repeat"]["pitch"] = "1.5 mm"
    err = issue(validate(calo), "VOLUME_OVERLAP")
    assert err.path == "volumes[0].repeat" and "at least 2 mm" in err.hint and err.data["pairs"] == 49


def test_volume_inside_a_sibling_gets_the_parent_hint():
    report = validate(world([
        box("housing", ["10 cm", "10 cm", "5 cm"], [0, 0, "-30 cm"], "G4_Al"),
        {"name": "sensor", "shape": {"type": "tube", "rmax": "2 cm", "length": "1 cm"}, "material": "G4_Si",
         "position": ["1 cm", 0, "-31 cm"], "sensitive": True}]))
    err = issue(report, "VOLUME_OVERLAP")
    assert err.path == "volumes[1].parent" and "parent: housing" in err.hint
    assert "position: [10 mm, 0 mm, -10 mm]" in err.hint      # the fix, in the housing's frame


def test_following_the_parent_hint_fixes_it():
    report = validate(world([
        box("housing", ["10 cm", "10 cm", "5 cm"], [0, 0, "-30 cm"], "G4_Al"),
        {"name": "sensor", "shape": {"type": "tube", "rmax": "2 cm", "length": "1 cm"}, "material": "G4_Si",
         "parent": "housing", "position": ["10 mm", 0, "-10 mm"], "sensitive": True}]))
    assert report.ok
    assert report.summary["volumes"][1]["bounds_mm"]["min"] == [-10, -20, -315]


@pytest.mark.parametrize("volumes, ok", [
    # rotated boxes: crossing, then clear (exact separating-axis test)
    ([box("a", ["20 cm", "2 cm", "2 cm"]), box("b", ["20 cm", "2 cm", "2 cm"], [0, 0, "1.9 cm"], rotation=[0, 0, "45 deg"])], False),
    ([box("a", ["20 cm", "2 cm", "2 cm"]), box("b", ["20 cm", "2 cm", "2 cm"], [0, 0, "2.1 cm"], rotation=[0, 0, "45 deg"])], True),
    # a box in the wall of a hollow tube, then poking into the hole
    ([{"name": "p", "shape": {"type": "tube", "rmax": "10 cm", "rmin": "5 cm", "length": "20 cm"}, "material": "G4_Al"},
      box("d", ["2 cm"] * 3, ["7.5 cm", 0, 0], parent="p")], True),
    ([{"name": "p", "shape": {"type": "tube", "rmax": "10 cm", "rmin": "5 cm", "length": "20 cm"}, "material": "G4_Al"},
      box("d", ["2 cm"] * 3, ["5.5 cm", 0, 0], parent="p")], False),
    # a core inside the hole of a shell is not an overlap
    ([{"name": "shell", "shape": {"type": "sphere", "rmax": "50 cm", "rmin": "40 cm"}, "material": "G4_Fe"},
      {"name": "core", "shape": {"type": "sphere", "rmax": "39 cm"}, "material": "G4_WATER"}], True),
    # touching tubes in a grid, then a pitch 0.1 mm too small
    ([{"name": "s", "shape": {"type": "tube", "rmax": "5 mm", "length": "20 cm"}, "material": "G4_Fe",
       "repeat": {"count": [10, 10, 1], "pitch": ["1 cm", "1 cm", 0]}}], True),
    ([{"name": "s", "shape": {"type": "tube", "rmax": "5 mm", "length": "20 cm"}, "material": "G4_Fe",
       "repeat": {"count": [10, 10, 1], "pitch": ["9.9 mm", "1 cm", 0]}}], False),
    # a tube sticking out of the world
    ([{"name": "t", "shape": {"type": "tube", "rmax": "10 cm", "length": "50 cm"}, "material": "G4_Fe", "position": [0, 0, "1.8 m"]}], False),
    # a rotated box whose corner leaves the world
    ([box("a", ["1 m", "1 m", "1 m"], ["1.4 m", 0, 0])], True),
    ([box("a", ["1 m", "1 m", "1 m"], ["1.4 m", 0, 0], rotation=[0, 0, "45 deg"])], False),
])
def test_overlap_and_containment_cases(volumes, ok):
    report = validate(world(volumes))
    geometry_errors = [c for c in codes(report, "error") if c in ("VOLUME_OVERLAP", "VOLUME_OUTSIDE_PARENT")]
    assert (not geometry_errors) == ok, [i.format() for i in report.errors]


def test_structure_errors(calo):
    calo["volumes"][1]["parent"] = "absorbr"
    calo["volumes"].append(dict(calo["volumes"][0]))
    calo["volumes"].append(box("world", ["1 cm"] * 3))
    report = validate(calo)
    assert "absorber" in issue(report, "PARENT_UNKNOWN").hint
    assert issue(report, "VOLUME_NAME_DUPLICATE").path == "volumes[2].name"
    assert issue(report, "VOLUME_NAME_RESERVED")


def test_parent_cycle():
    report = validate(world([box("a", ["1 cm"] * 3, parent="b"), box("b", ["1 cm"] * 3, parent="a")]))
    assert "a -> b -> a" in issue(report, "PARENT_CYCLE").message


def test_source_and_physics_names(calo):
    calo["source"].update(particle="electron", position=[0, 0, "-5 m"])
    calo["physics"]["list"] = "FTFP_BERT_EMZZ"
    report = validate(calo)
    assert "'e-'" in issue(report, "PARTICLE_UNKNOWN").hint
    assert "world spans +-500 mm" in issue(report, "SOURCE_OUTSIDE_WORLD").message
    assert "FTFP_BERT_EMZ" in issue(report, "PHYSICS_LIST_UNKNOWN").hint


@pytest.mark.parametrize("name", ["FTFP_BERT", "FTFP_BERT_EMZ", "QGSP_BIC_HP", "Shielding", "QBBC", "QGSP_BIC_HP_EMY",
                                  "FTFP_BERT_LIV"])
def test_physics_lists_accepted(calo, name):
    calo["physics"]["list"] = name
    assert validate(calo).ok


@pytest.mark.parametrize("name", ["QGSP_BERT_HP_EMY", "ShieldingM", "QGSP_BIC_AllHP", "LBE", "FTFP_BERT_HPT",
                                  "QGSP_INCLXX_EMZ"])
def test_reference_lists_geant4_pybind_cannot_build_are_rejected(calo, name):
    calo["physics"]["list"] = name
    report = validate(calo)
    assert not report.ok and "FTFP_BERT" in issue(report, "PHYSICS_LIST_UNSUPPORTED").hint


def test_name_mistakes_are_reported_alongside_schema_errors(calo):
    """One round should surface everything, so an agent does not need one round per mistake."""
    calo["world"]["material"] = "air"
    calo["volumes"][0]["material"] = "lead"
    calo["volumes"][0]["shape"]["size"][2] = 5
    calo["source"]["particle"] = "electron"
    report = validate(calo)
    assert set(codes(report)) == {"SPEC_UNIT_MISSING", "MATERIAL_UNKNOWN", "PARTICLE_UNKNOWN"}
    assert len(report.errors) == 4


def test_beam_that_misses_and_thin_sensor(calo):
    calo["source"]["direction"] = [1, 0, 0]
    calo["volumes"][1]["shape"]["size"] = ["20 cm", "20 cm", "0.3 mm"]
    report = validate(calo)
    assert report.ok                                            # warnings do not block a run
    assert "0.06 mm" in issue(report, "PRODUCTION_CUT_COARSE").hint
    assert "[500 mm, 0 mm, -100 mm]" in issue(report, "BEAM_MISSES_SENSITIVE").message


def test_advisory_checks(calo):
    calo["volumes"][1]["sensitive"] = False
    calo["volumes"][0]["shape"]["size"] = ["20 cm", "20 cm", "0.5 nm"]
    calo["source"].update(energy="5 eV", position=[0, 0, "1 mm"])
    calo["source"]["position_sigma"] = ["20 cm", 0, 0]
    calo["run"]["events"] = 10_000_000
    report = validate(calo)
    for code in ("NO_SENSITIVE_VOLUME", "UNIT_SUSPECT", "ENERGY_SUSPECT", "SOURCE_SPREAD_OUTSIDE_WORLD"):
        assert issue(report, code).severity == "warning"
    assert issue(report, "SOURCE_INSIDE_VOLUME").severity == "info"
    calo["source"]["energy"] = "50 GeV"
    assert issue(validate(calo), "RUN_COST").severity == "info"


def test_report_serialises(calo):
    import json

    calo["volumes"][1]["position"] = [0, 0, "3 mm"]
    report = validate(calo)
    payload = json.loads(json.dumps(report.to_dict()))
    assert payload["ok"] is False and payload["n_errors"] == 1
    assert payload["issues"][0].keys() >= {"code", "severity", "path", "message", "hint", "data"}
    assert "INVALID: 1 error(s)" in report.format()


def test_large_grids_validate_quickly():
    cells = {"name": "cell", "shape": {"type": "box", "size": ["3 cm", "3 cm", "4 mm"]}, "material": "G4_POLYSTYRENE",
             "position": [0, 0, "3 mm"], "repeat": {"count": [20, 20, 50], "pitch": ["3 cm", "3 cm", "6 mm"]}, "sensitive": True}
    plates = {"name": "plate", "shape": {"type": "box", "size": ["60 cm", "60 cm", "2 mm"]}, "material": "G4_Pb",
              "repeat": {"count": 50, "pitch": "6 mm", "axis": "z"}}
    start = time.time()
    report = validate(world([cells, plates]))
    assert report.ok and report.summary["n_placements"] == 20050
    assert time.time() - start < 20


def _tube(name, rmax, length, position, rotation=None, **extra):
    v = {"name": name, "shape": {"type": "tube", "rmax": f"{rmax} mm", "length": f"{length} mm"}, "material": "G4_Fe",
         "position": [f"{p} mm" for p in position], **extra}
    if rotation:
        v["rotation"] = [f"{r} deg" for r in rotation]
    return v


@pytest.mark.parametrize("eps, flagged", [(0.005, True), (-0.005, False), (0.0, False)])
def test_shallow_overlap_of_crossed_cylinders(eps, flagged):
    """Crossed cylinders touching away from any sampled point: found by the local search, not by sampling."""
    a = _tube("a", 30, 300, (0, 0, 0))
    b = _tube("b", 20, 300, (50 - eps, 0, 0), rotation=(90, 0, 0))
    report = validate(world([a, b]))
    assert report.spec is not None and set(codes(report, "error")) <= {"VOLUME_OVERLAP"}
    assert ("VOLUME_OVERLAP" in codes(report, "error")) is flagged


@pytest.mark.parametrize("eps, flagged", [(0.005, True), (-0.005, False)])
def test_shallow_protrusion_of_a_sphere_from_a_rotated_tube(eps, flagged):
    """A daughter sphere pressed against the side wall of a rotated tube, between sampled points."""
    import numpy as np
    from g4spec.geometry import rotation_matrix
    rot = (23.0, 41.0, -67.0)
    axis = rotation_matrix(*np.radians(rot)) @ np.array([0.0, 0.0, 1.0])
    side = np.cross(axis, [0.9, 0.2, -0.1]); side /= np.linalg.norm(side)
    local = rotation_matrix(*np.radians(rot)).T @ ((40 - 15 + eps) * side)   # in the mother's frame
    mother = _tube("mother", 40, 300, (0, 0, 0), rotation=rot)
    ball = {"name": "ball", "shape": {"type": "sphere", "rmax": "15 mm"}, "material": "G4_Fe", "parent": "mother",
            "position": [f"{float(x)!r} mm" for x in local]}
    report = validate(world([mother, ball]))
    assert report.spec is not None and set(codes(report, "error")) <= {"VOLUME_OUTSIDE_PARENT"}
    assert ("VOLUME_OUTSIDE_PARENT" in codes(report, "error")) is flagged


@pytest.mark.parametrize("tilt_rad, offset_mm, swap, ok", [
    (8e-6, 2.004, False, False),   # 8 urad apart: the far end of a 2 m bar reaches 4 um into its neighbour
    (8e-6, 2.004, True, False),    # the same pair listed in the other order
    (8e-6, 2.020, False, True),    # a true gap of 12 um despite the tilt
    (0.0, 2.004, False, True),     # identical rotations, 4 um apart
    (0.0, 2.000, False, True),     # identical rotations, touching
])
def test_nearly_equal_rotations_use_the_full_box_test(tilt_rad, offset_mm, swap, ok):
    import math
    from g4spec.geometry import rotation_matrix
    y = rotation_matrix(0, 0, math.radians(45))[:, 1] * offset_mm
    a = box("a", ["2000 mm", "2 mm", "2 mm"], rotation=[0, 0, "45 deg"])
    b = box("b", ["2000 mm", "2 mm", "2 mm"], [f"{y[0]:.12f} mm", f"{y[1]:.12f} mm", 0],
            rotation=[0, 0, f"{45 + math.degrees(tilt_rad):.12f} deg"])
    report = validate(world([b, a] if swap else [a, b]))
    assert ("VOLUME_OVERLAP" not in codes(report, "error")) == ok, [i.format() for i in report.errors]


@pytest.mark.parametrize("count, warned", [(30, True), (20, False)])
def test_containment_refinement_limit_is_reported(count, warned):
    can = {"name": "can", "shape": {"type": "tube", "rmax": "100 mm", "length": "1 m"}, "material": "G4_AIR"}
    beads = {"name": "bead", "shape": {"type": "sphere", "rmax": "5 mm"}, "material": "G4_Fe", "parent": "can",
             "position": ["94 mm", 0, "-400 mm"], "repeat": {"count": count, "pitch": "20 mm", "axis": "z", "anchor": "first"}}
    report = validate(world([can, beads]))
    assert not [i for i in report.errors if i.code in ("VOLUME_OUTSIDE_PARENT", "VOLUME_OVERLAP")]
    assert ("CONTAINMENT_CHECK_TRUNCATED" in codes(report, "warning")) == warned

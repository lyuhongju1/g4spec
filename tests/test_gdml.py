import xml.etree.ElementTree as ET

import pytest

from g4spec.gdml import compile_gdml, gdml_hash
from g4spec.issues import SpecError
from g4spec.spec import load_spec

from conftest import ZOO


def compiled(source):
    spec, issues = load_spec(source)
    assert spec is not None, issues
    return ET.fromstring(compile_gdml(spec))


def test_structure_of_a_layer_stack(calo):
    root = compiled(calo)
    solids = {s.get("name"): s for s in root.find("solids")}
    assert solids["absorber_solid"].attrib == {"name": "absorber_solid", "x": "200", "y": "200", "z": "2", "lunit": "mm"}
    volumes = [v.get("name") for v in root.find("structure")]
    assert volumes == ["absorber", "scintillator", "world"]          # daughters before the world
    world = root.find("structure/volume[@name='world']")
    placements = world.findall("physvol")
    assert len(placements) == 100
    assert placements[49].get("name") == "absorber__49" and placements[49].get("copynumber") == "49"
    assert placements[49].find("position").attrib == {"x": "0", "y": "0", "z": "295", "unit": "mm"}
    assert root.find("setup/world").get("ref") == "world"


def test_sensitive_volumes_are_tagged(calo):
    root = compiled(calo)
    aux = {a.get("auxtype"): a.get("auxvalue") for a in root.find("structure/volume[@name='scintillator']").findall("auxiliary")}
    assert aux == {"SensDet": "scintillator", "g4spec_depth": "0"}
    assert root.find("structure/volume[@name='absorber']").find("auxiliary") is None


def test_every_shape_and_custom_materials():
    root = compiled(ZOO)
    tags = {s.get("name"): s.tag for s in root.find("solids")}
    assert tags["slab_solid"] == "box" and tags["pipe_solid"] == "tube" and tags["core_solid"] == "orb"
    assert tags["shell_solid"] == "sphere" and tags["funnel_solid"] == "cone" and tags["prism_solid"] == "trd"
    wedge = root.find("solids/tube[@name='wedge_small_solid']")
    assert float(wedge.get("startphi")) == pytest.approx(20) and float(wedge.get("deltaphi")) == pytest.approx(70)
    materials = {m.get("name"): m for m in root.find("materials")}
    assert set(materials) == {"Mix", "Water2", "LYSO"}                 # NIST materials are referenced, not redefined
    assert [(c.get("ref"), c.get("n")) for c in materials["Water2"].findall("composite")] == [("H", "2"), ("O", "1")]
    assert sum(float(f.get("n")) for f in materials["LYSO"].findall("fraction")) == pytest.approx(1.0)
    # nesting: the pellet is placed inside the core, the pads inside the module
    assert root.find("structure/volume[@name='core']/physvol/volumeref").get("ref") == "pellet"
    module = root.find("structure/volume[@name='module']")
    assert len(module.findall("physvol")) == 10                        # 1 board + 9 pads
    assert module.find("physvol[@name='pad__4']/rotation") is not None
    aux = {a.get("auxtype"): a.get("auxvalue") for a in root.find("structure/volume[@name='pad']").findall("auxiliary")}
    assert aux["g4spec_depth"] == "0"


def test_output_is_deterministic(calo):
    spec, _ = load_spec(calo)
    first, second = compile_gdml(spec), compile_gdml(spec)
    assert first == second and len(gdml_hash(first)) == 64
    calo["volumes"][0]["shape"]["size"] = ["200 mm", "0.2 m", "0.2 cm"]   # same geometry, different spelling
    respelled, _ = load_spec(calo)
    assert compile_gdml(respelled) == first


def test_invalid_geometry_is_never_written(calo):
    calo["volumes"][1]["position"] = [0, 0, "3 mm"]
    spec, _ = load_spec(calo)
    with pytest.raises(SpecError) as exc:
        compile_gdml(spec)
    assert exc.value.issues[0].code == "VOLUME_OVERLAP"

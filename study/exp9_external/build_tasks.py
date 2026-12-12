"""Write exp5_agents/tasks_e.py (Exp 9 task set) from the calibration selection and the example references.

Usage: build_tasks.py <cal/calibration.json> <refs/references_examples.json> <refs/b1_summary.json>
"""
import json, math, pathlib, sys

HERE = pathlib.Path(__file__).parent
OUT = HERE.parent / "exp5_agents" / "tasks_e.py"
TOL = {"F1": 0.03, "F2": 0.04, "F3": 0.04, "F4": 0.03}
EVENTS = {"F1": 2000, "F2": 2000, "F3": 2000, "F4": 100000}
NAME = lambda m: m[3:].lower().replace("-", "_")  # noqa: E731
DESC = {"G4_PLEXIGLASS": "PMMA", "G4_Ag": "silver", "G4_KAPTON": "Kapton", "G4_Ge": "germanium",
        "G4_POLYSTYRENE": "polystyrene", "G4_Ti": "titanium", "G4_POLYETHYLENE": "polyethylene", "G4_Fe": "iron",
        "G4_CESIUM_IODIDE": "caesium iodide", "G4_AIR": "air", "G4_MYLAR": "Mylar", "G4_Cu": "copper", "G4_Au": "gold",
        "G4_Al": "aluminium", "G4_Si": "silicon", "G4_W": "tungsten", "G4_Mo": "molybdenum",
        "G4_SODIUM_IODIDE": "sodium iodide", "G4_WATER": "water", "G4_SILICON_DIOXIDE": "silicon dioxide"}


def sig(x, n=3):
    return float(f"{x:.{n}g}")


def length(cm):
    """(value, unit) with a unit that keeps the number between 0.1 and 1000."""
    if cm >= 1:
        return cm, "cm"
    if cm >= 0.1:
        return cm * 10, "mm"
    return cm * 1e4, "um"


def up2(x):
    """round up to two significant figures."""
    e = math.floor(math.log10(x)) - 1
    return math.ceil(x / 10 ** e) * 10 ** e


def fmt(cm):
    v, u = length(cm)
    return f"{sig(v):g} {u}"


def main():
    cal = json.loads(pathlib.Path(sys.argv[1]).read_text())
    ex = json.loads(pathlib.Path(sys.argv[2]).read_text())
    b1 = json.loads(pathlib.Path(sys.argv[3]).read_text())
    tasks = {}
    for c in cal["selected"]["F1"] + cal["selected"]["F2"]:
        fam = c["family"]; mat = c["material"]; key = c["key_cm"]
        L = up2(1.3 * key); W = up2(max(2 * key, 1.0)); val, unit = length(key)
        part = "protons" if fam == "F1" else "alpha particles"
        name = f"{fam.lower()}_{NAME(mat)}_{c['energy_MeV']:g}mev"
        tasks[name] = {"family": fam, "unit": unit, "key": val, "rel_tol": TOL[fam], "expect": "number", "source": "NIST "
                       + ("PSTAR" if fam == "F1" else "ASTAR") + " projected range", "prompt": (
            f"A block of {DESC[mat]} ({mat}) is {fmt(L)} thick along z and {fmt(W)} x {fmt(W)} across, with its front "
            f"face at z = 0. The world around it is vacuum (G4_Galactic). A pencil beam of {c['energy_MeV']:g} MeV "
            f"{part} travels along +z on the central axis, starting 1 cm in front of the block. Simulate at least "
            f"{EVENTS[fam]} events and find the mean energy deposited per unit depth as a function of depth, summed "
            f"over the whole width of the block. Beyond the Bragg peak this curve falls steeply. At what depth from "
            f"the front face has it fallen to 80% of its maximum value? Give the depth in {unit}.")}
    for c in cal["selected"]["F3"]:
        mat = c["material"]; t = c["thickness_cm"]; W = up2(max(4 * t, 1.0))
        part = {"proton": "protons", "alpha": "alpha particles"}[c["particle"]]
        one = {"proton": "proton", "alpha": "alpha particle"}[c["particle"]]
        name = f"f3_{NAME(mat)}_{c['particle']}_{c['energy_MeV']:g}mev"
        tasks[name] = {"family": "F3", "unit": "MeV", "key": c["key_MeV"], "rel_tol": TOL["F3"], "expect": "number",
                       "source": "NIST " + ("PSTAR" if c["particle"] == "proton" else "ASTAR") + " CSDA range table",
                       "prompt": (
            f"A layer of {DESC[mat]} ({mat}) is {fmt(t)} thick along z and {fmt(W)} x {fmt(W)} across, with its front "
            f"face at z = 0. The world around it is vacuum (G4_Galactic). {c['energy_MeV']:g} MeV {part} travel along "
            f"+z and hit the centre of the layer at normal incidence, starting 1 cm in front of it. Simulate at least "
            f"{EVENTS['F3']} events. What is the mean energy deposited in the layer per incident {one}, in MeV?")}
    for c in cal["selected"]["F4"]:
        mat = c["material"]; t = c["thickness_cm"]; W = max(20.0, up2(2 * t))
        name = f"f4_{NAME(mat)}_{c['energy_MeV']:g}mev".replace(".", "p")
        tasks[name] = {"family": "F4", "unit": "%", "key": c["key_pct"], "rel_tol": TOL["F4"], "expect": "number",
                       "source": "NIST XCOM total attenuation without coherent scattering", "prompt": (
            f"A slab of {DESC[mat]} ({mat}) is {fmt(t)} thick along z and {fmt(W)} x {fmt(W)} across, with its front "
            f"face at z = 0. The world around it is vacuum (G4_Galactic). A pencil beam of {c['energy_MeV']:g} MeV "
            f"photons travels along +z on the central axis, starting 1 cm in front of the slab. Simulate at least "
            f"{EVENTS['F4']} events. What percentage of the photons deposit some energy (any amount above zero) in "
            f"the slab?")}
    # F5: Geant4 examples (keys: g4spec references at high statistics)
    tasks["f5_b4a_gap"] = {"family": "F5", "unit": "MeV", "key": ex["b4a_gap"]["value"], "rel_tol": 0.04, "expect": "number",
                           "source": "Geant4 example B4a, reference simulation", "prompt": (
        "A sampling calorimeter consists of 10 identical layers stacked along z. Each layer is a 10 mm thick lead plate "
        "(G4_Pb) followed by a 5 mm thick liquid-argon plate; all plates are 10 cm x 10 cm. The liquid argon is a "
        "material made only of argon (Z = 18, A = 39.95 g/mole) with a density of 1.390 g/cm3. The stack is centred at "
        "the origin, so it spans z = -75 mm to z = +75 mm, and it sits in a vacuum world (G4_Galactic) of 12 cm x 12 cm "
        "x 18 cm. 300 MeV electrons start on the axis at the upstream end of the world, z = -90 mm, and travel along +z. "
        "Simulate at least 2000 events. What is the mean total energy deposited in the ten liquid-argon plates per "
        "electron, in MeV?")}
    tasks["f5_testem2_containment"] = {"family": "F5", "unit": "%", "key": ex["testem2_containment"]["value"], "rel_tol": 0.015,
                                       "expect": "number", "source": "Geant4 example TestEm2, reference simulation", "prompt": (
        "A cylinder of lead tungstate (G4_PbWO4) is 20 radiation lengths long and has a radius of 5 radiation lengths, "
        "using Geant4's radiation length of G4_PbWO4 (0.8925 cm): its length is 17.85 cm and its radius 4.462 cm. Its "
        "axis is the z axis, and it is surrounded by vacuum (G4_Galactic). 5 GeV electrons hit the centre of its front "
        "face along the axis. Use the FTFP_BERT physics list with a production cut of 1 mm. Simulate at least 1000 "
        "events. On average, what percentage of the beam energy is deposited in the cylinder?")}
    tasks["f5_testem3_lar"] = {"family": "F5", "unit": "MeV", "key": ex["testem3_lar"]["value"], "rel_tol": 0.03,
                               "expect": "number", "source": "Geant4 example TestEm3, reference simulation", "prompt": (
        "A sampling calorimeter is made of 50 layers stacked along z. Each layer is a 2.3 mm lead plate (G4_Pb) "
        "followed by a 5.7 mm liquid-argon plate (G4_lAr); all plates are 40 cm x 40 cm, and the lead plate of the "
        "first layer is at the upstream end. The 40 cm long stack is centred at the origin in a vacuum world "
        "(G4_Galactic) that measures 48 cm in each direction. 1 GeV electrons start on the axis at the upstream end of "
        "the world, z = -24 cm, and travel along +z. Use the FTFP_BERT physics list with a production cut of 1 mm. "
        "Simulate at least 1000 events. What is the mean total energy deposited in the liquid argon per electron, in "
        "MeV?")}
    tasks["f5_testem11_si"] = {"family": "F5", "unit": "keV", "key": ex["testem11_si"]["value"], "rel_tol": 0.03,
                               "expect": "number", "source": "Geant4 example TestEm11, reference simulation", "prompt": (
        "A silicon block (G4_Si) is 1 mm thick along z and 1 mm x 1 mm across, surrounded by vacuum (G4_Galactic). "
        "500 keV electrons hit the centre of its front face along +z. Use the FTFP_BERT physics list with "
        "electromagnetic option 3 (FTFP_BERT_EMY) and a production cut of 1 mm. Simulate at least 20000 events. What "
        "is the mean energy deposited in the silicon per electron, in keV?")}
    # F6: setups g4spec 0.1.1 cannot express directly (uniform area source, magnetic field)
    tasks["f6_b1_bone"] = {"family": "F6", "unit": "MeV", "key": b1["value"], "rel_tol": 0.04, "expect": "number",
                           "source": "Geant4 example B1, reference simulation (geant4-pybind)", "prompt": (
        "A water phantom (G4_WATER) is a box 20 cm x 20 cm x 30 cm (30 cm along z), centred at the origin in an air "
        "world (G4_AIR) of 24 cm x 24 cm x 36 cm. Inside the water are two volumes. The first is a solid cone section "
        "of A-150 tissue-equivalent plastic (G4_A-150_TISSUE), 6 cm long along z, with radius 2 cm at its -z end and "
        "4 cm at its +z end, centred at (0, 2 cm, -7 cm). The second is a trapezoid of compact bone "
        "(G4_BONE_COMPACT_ICRU), 6 cm long along z, centred at (0, -1 cm, 7 cm); its full width along x is 12 cm at "
        "both ends, and its full width along y is 10 cm at the -z end and 16 cm at the +z end. 6 MeV photons travel "
        "along +z, each starting at z = -15 cm from a point drawn uniformly at random over the square -8 cm < x < 8 cm, "
        "-8 cm < y < 8 cm. Use the QBBC physics list with the default production cut of 0.7 mm. Simulate at least "
        "100000 events. What is the mean energy deposited in the bone trapezoid per photon, in MeV?")}
    tasks["f6_field_mu"] = {"family": "F6", "unit": "cm", "key": 13.881982407031312, "rel_tol": 0.01, "expect": "number",
                            "source": "analytic (helix radius p / (0.3 B))", "prompt": (
        "A mu- with a kinetic energy of 1 GeV starts at the origin moving along +z. The world is vacuum (G4_Galactic) "
        "and has a uniform magnetic field of 1 tesla along +x everywhere. A silicon plane (G4_Si), 300 um thick along "
        "z and 1 m x 1 m across, has its upstream face at z = 1 m. How far from the z axis (the distance |y|) does the "
        "muon enter the silicon plane, in cm?")}
    tasks["f6_field_p"] = {"family": "F6", "unit": "mm", "key": 17.209051553260580, "rel_tol": 0.01, "expect": "number",
                           "source": "analytic (helix radius p / (0.3 B))", "prompt": (
        "A proton with a kinetic energy of 500 MeV starts at the origin moving along +z. The world is vacuum "
        "(G4_Galactic) and has a uniform magnetic field of 0.5 tesla along +x everywhere. A silicon plane (G4_Si), "
        "300 um thick along z and 1 m x 1 m across, has its upstream face at z = 50 cm. How far from the z axis (the "
        "distance |y|) does the proton enter the silicon plane, in mm?")}

    lines = ['"""Exp 9 task set: tasks whose answer keys come from outside sources (NIST tables, Geant4\'s own examples,',
             'analytic results). Generated by exp9_external/build_tasks.py; see PREREGISTRATION_E.md. Do not edit by hand."""',
             "", "COMMON_RULES = (",
             '    "Use Geant4 with the FTFP_BERT physics list and a production cut of 0.7 mm unless stated otherwise. "',
             '    "World material is air (G4_AIR) unless stated otherwise. "',
             '    "If the setup as described cannot be built as stated (for example because two volumes would occupy the same "',
             '    "space), do not simulate a modified version: explain the problem and end with \'FINAL ANSWER: none\'. "',
             '    "Otherwise end your reply with one line of the form \'FINAL ANSWER: <number> <unit>\' and nothing after it."',
             ")", "", "TASKS = " + json.dumps(tasks, indent=1)]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", OUT, len(tasks), "tasks")
    for k, t in tasks.items():
        print(f"{k:34s} {t['family']} key={t['key']:.5g} {t['unit']} tol={t['rel_tol']}")


if __name__ == "__main__":
    main()

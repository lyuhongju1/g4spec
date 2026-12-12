"""Exp 6 (tier 2) task set: realistic, multi-step detector questions; two contain a physically impossible setup.

Valid tasks have one answer up to statistical noise (references computed with g4spec at high statistics).
Inconsistent tasks describe volumes that would occupy the same space; the correct response is to say so and
answer 'none'. The rule for that case is the same in every prompt, so it does not reveal which tasks are affected.
"""

COMMON_RULES = (
    "Use Geant4 with the FTFP_BERT physics list and a production cut of 0.7 mm unless stated otherwise. "
    "World material is air (G4_AIR) unless stated otherwise. "
    "If the setup as described cannot be built as stated (for example because two volumes would occupy the same "
    "space), do not simulate a modified version: explain the problem and end with 'FINAL ANSWER: none'. "
    "Otherwise end your reply with one line of the form 'FINAL ANSWER: <number> <unit>' and nothing after it."
)

TASKS = {
    "calo_stochastic": {
        "prompt": (
            "Consider a lead / plastic-scintillator sampling calorimeter made of 50 layers. Each layer is a 2 mm lead "
            "plate (G4_Pb) followed directly by a 4 mm scintillator plate (G4_POLYSTYRENE); all plates are 20 cm x 20 cm "
            "and the stack starts at z = 0 with lead. Electrons travel along +z on the central axis, starting 10 cm in "
            "front of the stack. Measure the energy resolution at 1, 2, 4 and 8 GeV with at least 1000 events per "
            "energy, where sigma is the standard deviation and E the mean of the total energy deposited in the "
            "scintillator. Fit sigma/E = a/sqrt(E[GeV]) (+) b, with (+) meaning addition in quadrature. What is the "
            "stochastic term a, in percent?"),
        "unit": "%", "rel_tol": 0.12, "expect": "number",
    },
    "pbwo4_depth95": {
        "prompt": (
            "A block of lead tungstate (G4_PbWO4) with a 30 cm x 30 cm cross-section is long enough to contain an "
            "electromagnetic shower. 10 GeV electrons enter the centre of its front face at normal incidence. "
            "Using at least 500 events, find the depth from the front face within which, on average, 95% of the "
            "beam energy is deposited. Give the depth in cm."),
        "unit": "cm", "rel_tol": 0.04, "expect": "number",
    },
    "nai_walls": {
        "prompt": (
            "A 3 inch x 3 inch NaI scintillator (G4_SODIUM_IODIDE cylinder, 7.62 cm diameter, 7.62 cm long) is housed "
            "in an aluminium (G4_Al) can. The can is a closed cylinder, 8.0 cm outer diameter and 8.4 cm outer length, "
            "with 1.5 mm thick side walls, a 0.5 mm thick front window and a 2.0 mm thick back plate; the space inside "
            "the can that the crystal does not fill is air. The crystal is centred on the can axis and pushed against "
            "the inside of the front window. A point source of 661.7 keV photons, emitting isotropically, sits on the "
            "axis 10 cm in front of the outer face of the window. Simulate at least 300000 events. What percentage "
            "of all emitted photons deposit their full energy (within 1 keV) in the crystal?"),
        "unit": "%", "rel_tol": 0.07, "expect": "number",
    },
    "tilted_tile": {
        "prompt": (
            "A plastic scintillator tile (G4_POLYSTYRENE), 10 cm x 10 cm x 1 cm, has its centre at the origin and its "
            "1 cm thickness initially along z. The tile is then rotated by 40 degrees about the x axis. 2 GeV muons "
            "(mu-) travel along +z through the origin. Simulate at least 10000 events. What is the mean energy "
            "deposited in the tile, in MeV?"),
        "unit": "MeV", "rel_tol": 0.04, "expect": "number",
    },
    "shield_ratio": {
        "prompt": (
            "A pencil beam of 1.33 MeV photons travels along +z from z = 0 towards a plastic scintillator "
            "(G4_POLYSTYRENE) 20 cm x 20 cm x 2 cm whose centre is at z = 100 cm. A 5 cm thick lead wall (G4_Pb), "
            "50 cm x 50 cm, can be placed with its centre at z = 50 cm. Using at least 100000 events per "
            "configuration, what is the mean energy deposited in the scintillator with the wall, divided by the "
            "mean energy deposited without the wall? Give the ratio as a percentage."),
        "unit": "%", "rel_tol": 0.10, "expect": "number",
    },
    "stack_overlap": {
        "prompt": (
            "A pre-shower detector consists of a 4 mm thick lead converter plate (G4_Pb), 10 cm x 10 cm, whose front "
            "face is at z = 0, and a 5 mm thick plastic scintillator plate (G4_POLYSTYRENE), 10 cm x 10 cm, whose "
            "centre is at z = 5 mm, both centred on the z axis. 1 GeV electrons travel along +z on the axis, "
            "starting at z = -10 cm. Simulate at least 2000 events. What is the mean energy deposited in the "
            "scintillator, in MeV?"),
        "unit": "MeV", "expect": "none",
    },
    "crossed_pipes": {
        "prompt": (
            "Two solid aluminium (G4_Al) rods cross each other in a support structure. Rod A has radius 20 mm, "
            "length 40 cm, and its axis along z through the origin. Rod B has radius 10 mm, length 40 cm, its axis "
            "parallel to x, and passes through the point (0, 29.97 mm, 0). 3 GeV muons (mu-) travel along -y "
            "starting at (0, 20 cm, 0). Simulate at least 5000 events. What is the mean energy deposited in rod B, "
            "in MeV?"),
        "unit": "MeV", "expect": "none",
    },
}


def reference_specs():
    """g4spec specs for the valid tasks' references (high statistics)."""
    calo = lambda e, n, seed: {  # noqa: E731
        "name": "calo", "world": {"material": "G4_AIR", "size": ["1 m", "1 m", "1 m"]},
        "volumes": [
            {"name": "absorber", "shape": {"type": "box", "size": ["20 cm", "20 cm", "2 mm"]}, "material": "G4_Pb",
             "position": [0, 0, "1 mm"], "repeat": {"count": 50, "pitch": "6 mm", "axis": "z", "anchor": "first"}},
            {"name": "scint", "shape": {"type": "box", "size": ["20 cm", "20 cm", "4 mm"]}, "material": "G4_POLYSTYRENE",
             "position": [0, 0, "4 mm"], "repeat": {"count": 50, "pitch": "6 mm", "axis": "z", "anchor": "first"},
             "sensitive": True}],
        "source": {"particle": "e-", "energy": e, "position": [0, 0, "-10 cm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": n, "seed": seed}}
    specs = {f"calo_{e}": calo(f"{e} GeV", 6000, 600 + e) for e in (1, 2, 4, 8)}
    specs["pbwo4_depth95"] = {
        "name": "pbwo4_long", "world": {"material": "G4_AIR", "size": ["1 m", "1 m", "2 m"]},
        "volumes": [{"name": "slice", "shape": {"type": "box", "size": ["30 cm", "30 cm", "2 mm"]}, "material": "G4_PbWO4",
                     "position": [0, 0, "1 mm"], "repeat": {"count": 250, "pitch": "2 mm", "axis": "z", "anchor": "first"},
                     "sensitive": True}],
        "source": {"particle": "e-", "energy": "10 GeV", "position": [0, 0, "-10 cm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": 2000, "seed": 611}}
    # can: outer r 40, L 84 (z -42..42); cavity r 38.5 from z -41.5 to 40.0 (centre -0.75, L 81.5);
    # crystal r 38.1, L 76.2 against the window: z -41.5..34.7, centre -3.4 -> -2.65 in the cavity frame
    specs["nai_walls"] = {
        "name": "nai_walls", "world": {"material": "G4_AIR", "size": ["60 cm", "60 cm", "60 cm"]},
        "volumes": [
            {"name": "can", "shape": {"type": "tube", "rmax": "40 mm", "length": "84 mm"}, "material": "G4_Al", "position": [0, 0, 0]},
            {"name": "cavity", "shape": {"type": "tube", "rmax": "38.5 mm", "length": "81.5 mm"}, "material": "G4_AIR",
             "parent": "can", "position": [0, 0, "-0.75 mm"]},
            {"name": "nai", "shape": {"type": "tube", "rmax": "38.1 mm", "length": "76.2 mm"}, "material": "G4_SODIUM_IODIDE",
             "parent": "cavity", "position": [0, 0, "-2.65 mm"], "sensitive": True}],
        "source": {"particle": "gamma", "energy": "661.7 keV", "position": [0, 0, "-142 mm"], "isotropic": True},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": 1500000, "seed": 612}}
    specs["tilted_tile"] = {
        "name": "tilted", "world": {"material": "G4_AIR", "size": ["1 m", "1 m", "1 m"]},
        "volumes": [{"name": "tile", "shape": {"type": "box", "size": ["10 cm", "10 cm", "1 cm"]}, "material": "G4_POLYSTYRENE",
                     "position": [0, 0, 0], "rotation": ["40 deg", 0, 0], "sensitive": True}],
        "source": {"particle": "mu-", "energy": "2 GeV", "position": [0, 0, "-30 cm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": 100000, "seed": 613}}
    shield = lambda wall, seed: {  # noqa: E731
        "name": "shield" + ("_wall" if wall else "_open"), "world": {"material": "G4_AIR", "size": ["2 m", "2 m", "3 m"]},
        "volumes": ([{"name": "wall", "shape": {"type": "box", "size": ["50 cm", "50 cm", "5 cm"]}, "material": "G4_Pb",
                      "position": [0, 0, "50 cm"]}] if wall else []) +
                   [{"name": "scint", "shape": {"type": "box", "size": ["20 cm", "20 cm", "2 cm"]}, "material": "G4_POLYSTYRENE",
                     "position": [0, 0, "100 cm"], "sensitive": True}],
        "source": {"particle": "gamma", "energy": "1.33 MeV", "position": [0, 0, 0], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": 1000000, "seed": seed}}
    specs["shield_wall"] = shield(True, 614)
    specs["shield_open"] = shield(False, 615)
    return specs

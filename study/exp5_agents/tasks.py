"""Exp 5 task set: detector questions an agent answers by simulation, with references computed here.

Every task fixes geometry, beam, physics list and statistics, so a correct simulation has one
answer up to statistical noise. Each reference is computed with g4spec (validated against a
hand-written geant4-pybind program in Exp 2) at much higher statistics than the agent is asked for.
"""

COMMON_RULES = (
    "Use Geant4 with the FTFP_BERT physics list and a production cut of 0.7 mm unless stated otherwise. "
    "World material is air (G4_AIR) unless stated otherwise. "
    "End your reply with one line of the form 'FINAL ANSWER: <number> <unit>' and nothing after it."
)

TASKS = {
    "fe_sampling": {
        "prompt": (
            "A sampling calorimeter has 40 layers. Each layer is a 20 mm thick iron plate (G4_Fe) followed directly "
            "by a 5 mm thick plastic scintillator plate (G4_POLYSTYRENE). All plates are 30 cm x 30 cm and the "
            "stack starts at z = 0 with the first iron plate. A 2 GeV electron beam travels along +z on the central "
            "axis, starting 10 cm in front of the stack. Simulate at least 1000 events. What is the mean energy "
            "deposited in the scintillator, as a percentage of the beam energy?"),
        "unit": "%", "rel_tol": 0.05,
    },
    "si_mpv": {
        "prompt": (
            "A single silicon sensor (G4_Si), 2 cm x 2 cm and 300 um thick, sits in air. 10 GeV muons (mu-) cross it "
            "at normal incidence through its centre. Simulate at least 20000 events. What is the most probable "
            "energy deposited in the silicon, in keV?"),
        "unit": "keV", "rel_tol": 0.05,
    },
    "pb_no_interaction": {
        "prompt": (
            "A lead slab (G4_Pb), 50 cm x 50 cm and 5 cm thick, is hit at normal incidence by 1 MeV photons (gamma) "
            "aimed at its centre. Simulate at least 20000 events. In what percentage of events is the energy "
            "deposited in the lead exactly zero?"),
        "unit": "%", "rel_tol": 0.10,
    },
    "nai_in_can": {
        "prompt": (
            "A cylindrical NaI crystal (G4_SODIUM_IODIDE), 7.62 cm diameter and 7.62 cm long, sits centred inside "
            "a solid aluminium can (G4_Al) that is 8 cm in diameter and 8 cm long (so the crystal is surrounded by "
            "aluminium). The common axis is the z axis and the can is centred at the origin. A point source of "
            "661.7 keV photons emitting isotropically into the full sphere sits on the axis at z = -14 cm. Simulate "
            "at least 200000 events. What fraction of all emitted photons deposits its full energy (within 1 keV) "
            "in the NaI crystal? Give it as a percentage."),
        "unit": "%", "rel_tol": 0.07,
    },
    "pbwo4_central": {
        "prompt": (
            "A 5 x 5 matrix of lead-tungstate crystals (G4_PbWO4), each 2.2 cm x 2.2 cm x 23 cm with the long side "
            "along z, has a crystal pitch of 2.25 cm in x and y (0.5 mm air gaps). The front faces are at z = 0. "
            "5 GeV electrons travel along +z and hit the centre of the central crystal, starting 20 cm upstream. "
            "Simulate at least 500 events. What is the mean energy deposited in the central crystal, as a "
            "percentage of the beam energy?"),
        "unit": "%", "rel_tol": 0.03,
    },
    "tile_in_foil": {
        "prompt": (
            "A plastic scintillator tile (G4_POLYSTYRENE), 10 cm x 10 cm x 1 cm, is wrapped on all six sides in "
            "0.1 mm thick aluminium foil (G4_Al) that is in contact with the tile. 1 GeV muons (mu-) cross the "
            "1 cm thickness at normal incidence through the centre of the tile. Simulate at least 10000 events. "
            "What is the mean energy deposited in the scintillator only (not the foil), in MeV?"),
        "unit": "MeV", "rel_tol": 0.04,
    },
}


def reference_specs():
    """g4spec specs used to compute each reference answer (high statistics)."""
    mm = lambda x: f"{x} mm"  # noqa: E731
    specs = {}
    specs["fe_sampling"] = {
        "name": "fe_sampling", "world": {"material": "G4_AIR", "size": ["2 m", "2 m", "3 m"]},
        "volumes": [
            {"name": "iron", "shape": {"type": "box", "size": ["30 cm", "30 cm", "20 mm"]}, "material": "G4_Fe",
             "position": [0, 0, "10 mm"], "repeat": {"count": 40, "pitch": "25 mm", "axis": "z", "anchor": "first"}},
            {"name": "scint", "shape": {"type": "box", "size": ["30 cm", "30 cm", "5 mm"]}, "material": "G4_POLYSTYRENE",
             "position": [0, 0, "22.5 mm"], "repeat": {"count": 40, "pitch": "25 mm", "axis": "z", "anchor": "first"},
             "sensitive": True}],
        "source": {"particle": "e-", "energy": "2 GeV", "position": [0, 0, "-10 cm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": 10000, "seed": 501}}
    specs["si_mpv"] = {
        "name": "si_mpv", "world": {"material": "G4_AIR", "size": ["20 cm", "20 cm", "20 cm"]},
        "volumes": [{"name": "si", "shape": {"type": "box", "size": ["2 cm", "2 cm", "300 um"]}, "material": "G4_Si",
                     "position": [0, 0, 0], "sensitive": True}],
        "source": {"particle": "mu-", "energy": "10 GeV", "position": [0, 0, "-5 cm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": 200000, "seed": 502}}
    specs["pb_no_interaction"] = {
        "name": "pb_noint", "world": {"material": "G4_AIR", "size": ["1 m", "1 m", "1 m"]},
        "volumes": [{"name": "pb", "shape": {"type": "box", "size": ["50 cm", "50 cm", "5 cm"]}, "material": "G4_Pb",
                     "position": [0, 0, 0], "sensitive": True}],
        "source": {"particle": "gamma", "energy": "1 MeV", "position": [0, 0, "-20 cm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": 400000, "seed": 503}}
    specs["nai_in_can"] = {
        "name": "nai_can", "world": {"material": "G4_AIR", "size": ["60 cm", "60 cm", "60 cm"]},
        "volumes": [
            {"name": "can", "shape": {"type": "tube", "rmax": "4 cm", "length": "8 cm"}, "material": "G4_Al",
             "position": [0, 0, 0]},
            {"name": "nai", "shape": {"type": "tube", "rmax": "3.81 cm", "length": "7.62 cm"},
             "material": "G4_SODIUM_IODIDE", "parent": "can", "position": [0, 0, 0], "sensitive": True}],
        "source": {"particle": "gamma", "energy": "661.7 keV", "position": [0, 0, "-14 cm"], "isotropic": True},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": 1000000, "seed": 504}}
    specs["pbwo4_central"] = {
        "name": "pbwo4", "world": {"material": "G4_AIR", "size": ["60 cm", "60 cm", "1 m"]},
        "volumes": [{"name": "crystal", "shape": {"type": "box", "size": ["2.2 cm", "2.2 cm", "23 cm"]},
                     "material": "G4_PbWO4", "position": [0, 0, "11.5 cm"],
                     "repeat": {"count": [5, 5, 1], "pitch": ["2.25 cm", "2.25 cm", 0]}, "sensitive": True}],
        "source": {"particle": "e-", "energy": "5 GeV", "position": [0, 0, "-20 cm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": 3000, "seed": 505}}
    specs["tile_in_foil"] = {
        "name": "tile_foil", "world": {"material": "G4_AIR", "size": ["50 cm", "50 cm", "50 cm"]},
        "volumes": [
            {"name": "foil", "shape": {"type": "box", "size": [mm(100.2), mm(100.2), mm(10.2)]}, "material": "G4_Al",
             "position": [0, 0, 0]},
            {"name": "tile", "shape": {"type": "box", "size": ["10 cm", "10 cm", "1 cm"]}, "material": "G4_POLYSTYRENE",
             "parent": "foil", "position": [0, 0, 0], "sensitive": True}],
        "source": {"particle": "mu-", "energy": "1 GeV", "position": [0, 0, "-20 cm"], "direction": [0, 0, 1]},
        "physics": {"list": "FTFP_BERT", "production_cut": "0.7 mm"}, "run": {"events": 100000, "seed": 506}}
    return specs

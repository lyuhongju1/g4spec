"""Exp 15: build the harder task set (tasks_h.py) and its answer keys.

Each task has a prompt and a g4spec specification of the geometry it describes. The key is the observable from a long
g4spec simulation of that specification (seed 7, n_key events), and the tolerance is max(3%, 4 times the relative
statistical error an agent would have at the minimum number of events the prompt asks for). Usage:
build_tasks_h.py <g4spec repo> <work dir>   (run at below-normal priority; writes tasks_h.py and keys_h.json here)
"""
import json, os, pathlib, sys
HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE)); import lowprio  # noqa: F401
repo, work = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]); os.environ["G4SPEC_RUNS_DIR"] = str(work)
sys.path.insert(0, str(repo / "src"))
from g4spec import runner
from g4spec.validate import validate
import numpy as np, pyarrow.parquet as pq

PHYS = {"list": "FTFP_BERT", "production_cut": "0.7 mm"}
AIR = lambda *s: {"material": "G4_AIR", "size": list(s)}  # noqa: E731
VAC = lambda *s: {"material": "G4_Galactic", "size": list(s)}  # noqa: E731
T = {}

def task(name, prompt, spec, n_min, n_key, obs, unit, scale=1.0):
    T[name] = dict(prompt=prompt, spec=spec, n_min=n_min, n_key=n_key, obs=obs, unit=unit, scale=scale)

# H1 NaI crystal in reflector in can, inside a lead ring; photopeak fraction (3 nesting levels)
task("h1_nai_can", (
 "An aluminium (G4_Al) can is a solid cylinder of radius 4.0 cm and length 8.0 cm with its axis along z, centred at z = 6 cm. "
 "Inside the can, centred in it, is a PTFE reflector (G4_TEFLON), a solid cylinder of radius 3.9 cm and length 7.8 cm. "
 "Inside the reflector, centred in it, is a sodium iodide crystal (G4_SODIUM_IODIDE), a cylinder of radius 3.81 cm and length 7.62 cm. "
 "A lead (G4_Pb) ring with inner radius 5 cm, outer radius 10 cm and length 20 cm along z is centred at z = 10 cm, around the can. "
 "Gamma rays of 661.7 keV start at (0, 0, -15 cm) and travel along +z, with a Gaussian beam spot of sigma 1 cm in x and in y. "
 "Simulate at least 20000 events. In what fraction of events is the energy deposited in the sodium iodide crystal at least 650 keV? "
 "Give the fraction as a number between 0 and 1."),
 {"name": "h1", "world": AIR("60 cm", "60 cm", "80 cm"), "volumes": [
   {"name": "ring", "shape": {"type": "tube", "rmin": "5 cm", "rmax": "10 cm", "length": "20 cm"}, "material": "G4_Pb", "position": [0, 0, "10 cm"]},
   {"name": "can", "shape": {"type": "tube", "rmax": "4 cm", "length": "8 cm"}, "material": "G4_Al", "position": [0, 0, "6 cm"]},
   {"name": "refl", "shape": {"type": "tube", "rmax": "3.9 cm", "length": "7.8 cm"}, "material": "G4_TEFLON", "parent": "can", "position": [0, 0, 0]},
   {"name": "nai", "shape": {"type": "tube", "rmax": "3.81 cm", "length": "7.62 cm"}, "material": "G4_SODIUM_IODIDE", "parent": "refl", "position": [0, 0, 0], "sensitive": True}],
  "source": {"particle": "gamma", "energy": "661.7 keV", "position": [0, 0, "-15 cm"], "direction": [0, 0, 1], "position_sigma": ["1 cm", "1 cm", 0]},
  "physics": PHYS}, 20000, 200000, ("frac_ge", 0.650), "")

# H2 HPGe well detector in a vacuum cryostat; full-energy efficiency for a source in the well
task("h2_hpge_well", (
 "An aluminium (G4_Al) end cap is a solid cylinder of radius 4.0 cm and length 9.0 cm with its axis along z, centred at the origin. "
 "Inside it, centred, is a vacuum region (G4_Galactic), a cylinder of radius 3.9 cm and length 8.8 cm. "
 "Inside the vacuum, centred at the origin, is a germanium crystal (G4_Ge), a cylinder of radius 3.0 cm and length 6.0 cm, so its front face is at z = -3 cm. "
 "A coaxial well of radius 0.6 cm is bored into the crystal from its front face to a depth of 4.0 cm; the well is part of the vacuum region. "
 "A point source at (0, 0, -1 cm), inside the well, emits 1332.5 keV gamma rays isotropically. "
 "Simulate at least 50000 events. In what fraction of events is the energy deposited in the germanium at least 1320 keV? "
 "Give the fraction as a number between 0 and 1."),
 {"name": "h2", "world": AIR("40 cm", "40 cm", "40 cm"), "volumes": [
   {"name": "cap", "shape": {"type": "tube", "rmax": "4 cm", "length": "9 cm"}, "material": "G4_Al", "position": [0, 0, 0]},
   {"name": "vac", "shape": {"type": "tube", "rmax": "3.9 cm", "length": "8.8 cm"}, "material": "G4_Galactic", "parent": "cap", "position": [0, 0, 0]},
   {"name": "ge_front", "shape": {"type": "tube", "rmin": "0.6 cm", "rmax": "3 cm", "length": "4 cm"}, "material": "G4_Ge", "parent": "vac", "position": [0, 0, "-1 cm"], "sensitive": True},
   {"name": "ge_back", "shape": {"type": "tube", "rmax": "3 cm", "length": "2 cm"}, "material": "G4_Ge", "parent": "vac", "position": [0, 0, "2 cm"], "sensitive": True}],
  "source": {"particle": "gamma", "energy": "1332.5 keV", "position": [0, 0, "-1 cm"], "isotropic": True},
  "physics": PHYS}, 50000, 200000, ("frac_ge", 1.320), "")

# H3 onion of spheres around a point source
task("h3_onion", (
 "A lead (G4_Pb) sphere of radius 3 cm is centred at the origin. It is enclosed by an aluminium (G4_Al) shell from radius 3 cm to 6 cm, "
 "which is enclosed by a water (G4_WATER) shell from radius 6 cm to 10 cm, all centred at the origin. "
 "A point source at the origin emits 2 MeV gamma rays isotropically. Simulate at least 100000 events. "
 "What is the mean energy deposited in the water per event? Give it in keV."),
 {"name": "h3", "world": AIR("40 cm", "40 cm", "40 cm"), "volumes": [
   {"name": "water", "shape": {"type": "sphere", "rmax": "10 cm"}, "material": "G4_WATER", "position": [0, 0, 0], "sensitive": True},
   {"name": "al", "shape": {"type": "sphere", "rmax": "6 cm"}, "material": "G4_Al", "parent": "water", "position": [0, 0, 0]},
   {"name": "pb", "shape": {"type": "sphere", "rmax": "3 cm"}, "material": "G4_Pb", "parent": "al", "position": [0, 0, 0]}],
  "source": {"particle": "gamma", "energy": "2 MeV", "position": [0, 0, 0], "isotropic": True},
  "physics": PHYS}, 100000, 1000000, ("mean",), "keV", 1000.0)

# H4 wrapped crystal matrix
def h4():
    vols = []
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            tag = f"{i + 1}{j + 1}"
            vols.append({"name": f"wrap{tag}", "shape": {"type": "box", "size": ["22.2 mm", "22.2 mm", "230 mm"]}, "material": "G4_MYLAR",
                         "position": [f"{22.2 * i:.1f} mm", f"{22.2 * j:.1f} mm", "115 mm"]})
            vols.append({"name": f"xtal{tag}", "shape": {"type": "box", "size": ["22 mm", "22 mm", "230 mm"]}, "material": "G4_PbWO4",
                         "parent": f"wrap{tag}", "position": [0, 0, 0], "sensitive": tag == "11"})
    return {"name": "h4", "world": AIR("60 cm", "60 cm", "1 m"), "volumes": vols,
            "source": {"particle": "e-", "energy": "2 GeV", "position": [0, 0, "-20 cm"], "direction": [0, 0, 1], "position_sigma": ["2 mm", "2 mm", 0]},
            "physics": PHYS}
task("h4_wrapped_matrix", (
 "A 3 x 3 matrix of lead tungstate crystals (G4_PbWO4) is built as follows. Each crystal is 2.2 cm x 2.2 cm across and 23 cm long along z. "
 "Each crystal is wrapped on its four long sides in Mylar (G4_MYLAR) 0.1 mm thick; the front and back faces are bare. "
 "The wrapped crystals are packed side by side with no gaps, the matrix is centred on the z axis, and all front faces are at z = 0. "
 "Electrons of 2 GeV start at (0, 0, -20 cm) and travel along +z, with a Gaussian beam spot of sigma 2 mm in x and in y. "
 "Simulate at least 500 events. What is the mean energy deposited in the central crystal per event? Give it in MeV."),
 h4(), 500, 4000, ("mean",), "MeV")

# H5 sampling modules: layers that exactly fill their envelopes
def h5():
    vols = [{"name": "module", "shape": {"type": "box", "size": ["10 cm", "10 cm", "5 cm"]}, "material": "G4_AIR",
             "position": [0, 0, "2.5 cm"], "repeat": {"count": 3, "pitch": "5 cm", "axis": "z", "anchor": "first"}}]
    vols.append({"name": "pb", "shape": {"type": "box", "size": ["10 cm", "10 cm", "4 mm"]}, "material": "G4_Pb", "parent": "module",
                 "position": [0, 0, "-23 mm"], "repeat": {"count": 5, "pitch": "10 mm", "axis": "z", "anchor": "first"}})
    vols.append({"name": "sc", "shape": {"type": "box", "size": ["10 cm", "10 cm", "6 mm"]}, "material": "G4_POLYSTYRENE", "parent": "module",
                 "position": [0, 0, "-18 mm"], "repeat": {"count": 5, "pitch": "10 mm", "axis": "z", "anchor": "first"}, "sensitive": True})
    return {"name": "h5", "world": AIR("1 m", "1 m", "1 m"), "volumes": vols,
            "source": {"particle": "e-", "energy": "1 GeV", "position": [0, 0, "-10 cm"], "direction": [0, 0, 1]}, "physics": PHYS}
task("h5_sampling_modules", (
 "A calorimeter is made of 3 modules placed one behind the other along z with no gaps; the front face of the first module is at z = 0. "
 "Each module is an air-filled (G4_AIR) box 10 cm x 10 cm across and 5 cm deep along z, and inside it are 5 layer pairs, each a lead (G4_Pb) plate "
 "4 mm thick followed by a plastic scintillator (G4_POLYSTYRENE) plate 6 mm thick, both 10 cm x 10 cm across. The layer pairs fill each module exactly, "
 "lead first. Electrons of 1 GeV start at (0, 0, -10 cm) and travel along +z on the axis. Simulate at least 1000 events. "
 "What is the mean total energy deposited in all scintillator plates per event? Give it in MeV."),
 h5(), 1000, 8000, ("mean",), "MeV")

# H6 beam pipe and silicon barrel with supports
def h6():
    vols = [{"name": "pipe", "shape": {"type": "tube", "rmin": "2.9 cm", "rmax": "3.0 cm", "length": "60 cm"}, "material": "G4_Be", "position": [0, 0, 0]}]
    for k, r in enumerate((4.0, 7.0, 10.0)):
        vols.append({"name": f"si{k}", "shape": {"type": "tube", "rmin": f"{r} cm", "rmax": f"{r + 0.03:.2f} cm", "length": "40 cm"}, "material": "G4_Si", "position": [0, 0, 0], "sensitive": True})
        vols.append({"name": f"cf{k}", "shape": {"type": "tube", "rmin": f"{r + 0.03:.2f} cm", "rmax": f"{r + 0.13:.2f} cm", "length": "40 cm"}, "material": "G4_C", "position": [0, 0, 0]})
    return {"name": "h6", "world": VAC("60 cm", "60 cm", "80 cm"), "volumes": vols,
            "source": {"particle": "pi+", "energy": "1 GeV", "position": [0, 0, 0], "direction": [1, 0, 0]}, "physics": PHYS}
task("h6_pipe_barrel", (
 "The world is vacuum (G4_Galactic). A beryllium (G4_Be) beam pipe along z has inner radius 2.9 cm, outer radius 3.0 cm and length 60 cm, centred at the origin. "
 "Around it are three silicon (G4_Si) barrel layers, cylindrical shells 300 um thick with inner radii 4.0 cm, 7.0 cm and 10.0 cm and length 40 cm, centred at the origin. "
 "Each silicon layer sits directly on a carbon (G4_C) support shell 1 mm thick that starts at the outer surface of the silicon. "
 "Positive pions (pi+) of 1 GeV start at the origin and travel along +x. Simulate at least 10000 events. "
 "What is the median, over events, of the total energy deposited in the three silicon layers? Give it in keV."),
 h6(), 10000, 100000, ("median",), "keV", 1000.0)

# H7 tilted sensors inside envelopes (tight after rotation)
def h7():
    return {"name": "h7", "world": AIR("20 cm", "20 cm", "40 cm"), "volumes": [
        {"name": "env", "shape": {"type": "box", "size": ["3 cm", "3 cm", "8 mm"]}, "material": "G4_AIR", "position": [0, 0, 0],
         "repeat": {"count": 5, "pitch": "2 cm", "axis": "z", "anchor": "first"}},
        {"name": "sensor", "shape": {"type": "box", "size": ["2 cm", "2 cm", "300 um"]}, "material": "G4_Si", "parent": "env",
         "position": [0, 0, 0], "rotation": [0, "20 deg", 0], "sensitive": True}],
        "source": {"particle": "pi-", "energy": "10 GeV", "position": [0, 0, "-10 cm"], "direction": [0, 0, 1], "position_sigma": ["3 mm", "3 mm", 0]},
        "physics": PHYS}
task("h7_tilted_sensors", (
 "Five detector planes are centred on the z axis at z = 0, 2, 4, 6 and 8 cm. Each plane is an air (G4_AIR) envelope box 3 cm x 3 cm across and 8 mm thick along z. "
 "Inside each envelope, at its centre, is a silicon (G4_Si) sensor 2 cm x 2 cm x 300 um (thin along z before rotation), rotated by 20 degrees about the y axis. "
 "Negative pions (pi-) of 10 GeV start at (0, 0, -10 cm) and travel along +z, with a Gaussian beam spot of sigma 3 mm in x and in y. "
 "Simulate at least 5000 events. For each event, take the total energy deposited in the five sensors and divide it by five. What is the median of this quantity over events? Give it in keV."),
 h7(), 5000, 50000, ("median_per", 5), "keV", 1000.0)

# H8 drift chamber with gas layers between thin walls
def h8():
    vols = [{"name": "inner", "shape": {"type": "tube", "rmin": "10 cm", "rmax": "10.1 cm", "length": "1 m"}, "material": "G4_Al", "position": [0, 0, 0]}]
    edges = np.linspace(101.0, 300.0, 5)
    for k in range(4):
        vols.append({"name": f"gas{k}", "shape": {"type": "tube", "rmin": f"{edges[k]:.4f} mm", "rmax": f"{edges[k + 1]:.4f} mm", "length": "1 m"},
                     "material": "G4_Ar", "position": [0, 0, 0], "sensitive": True})
    vols.append({"name": "outer", "shape": {"type": "tube", "rmin": "30 cm", "rmax": "30.2 cm", "length": "1 m"}, "material": "G4_Al", "position": [0, 0, 0]})
    return {"name": "h8", "world": VAC("1 m", "1 m", "1.5 m"), "volumes": vols,
            "source": {"particle": "mu-", "energy": "2 GeV", "position": [0, 0, 0], "direction": [1, 0, 0]}, "physics": PHYS}
task("h8_drift_chamber", (
 "The world is vacuum (G4_Galactic). A cylindrical drift chamber has its axis along z, length 1 m, centred at the origin. "
 "Its inner wall is aluminium (G4_Al) from radius 10.0 cm to 10.1 cm and its outer wall is aluminium from radius 30.0 cm to 30.2 cm. "
 "The space between the walls is argon gas (G4_Ar), divided into 4 concentric layers of equal thickness. "
 "Negative muons (mu-) of 2 GeV start at the origin and travel along +x. Simulate at least 10000 events. "
 "What is the mean total energy deposited in the argon per event? Give it in keV."),
 h8(), 10000, 100000, ("mean",), "keV", 1000.0)

# H9 staggered hodoscope
def h9():
    return {"name": "h9", "world": AIR("60 cm", "60 cm", "60 cm"), "volumes": [
        {"name": "barA", "shape": {"type": "box", "size": ["1 cm", "20 cm", "1 cm"]}, "material": "G4_POLYSTYRENE", "position": ["-3.5 cm", 0, 0],
         "repeat": {"count": 8, "pitch": "1 cm", "axis": "x", "anchor": "first"}, "sensitive": True},
        {"name": "barB", "shape": {"type": "box", "size": ["1 cm", "20 cm", "1 cm"]}, "material": "G4_POLYSTYRENE", "position": ["-3 cm", 0, "1 cm"],
         "repeat": {"count": 7, "pitch": "1 cm", "axis": "x", "anchor": "first"}, "sensitive": True}],
        "source": {"particle": "mu-", "energy": "3 GeV", "position": [0, 0, "-10 cm"], "direction": [0, 0, 1], "position_sigma": ["2 cm", "2 cm", 0]},
        "physics": PHYS}
task("h9_hodoscope", (
 "A hodoscope has two planes of plastic scintillator bars (G4_POLYSTYRENE), each bar 1 cm wide in x, 20 cm long in y and 1 cm thick in z. "
 "The first plane has 8 bars side by side with no gaps, centred at x = -3.5, -2.5, ..., 3.5 cm, with their centres at y = 0 and z = 0. "
 "The second plane has 7 bars side by side with no gaps, centred at x = -3, -2, ..., 3 cm, at y = 0 and z = 1 cm, so it sits directly behind the first plane. "
 "Negative muons (mu-) of 3 GeV start at (0, 0, -10 cm) and travel along +z, with a Gaussian beam spot of sigma 2 cm in x and in y. "
 "Simulate at least 5000 events. What is the mean total energy deposited in all bars per event? Give it in MeV."),
 h9(), 5000, 50000, ("mean",), "MeV")

# H10 tiles in a steel frame
def h10():
    vols = [{"name": "frame", "shape": {"type": "box", "size": ["50 cm", "50 cm", "2 cm"]}, "material": "G4_Fe", "position": [0, 0, 0]}]
    for k, (x, y) in enumerate(((-11, -11), (-11, 11), (11, -11), (11, 11))):
        vols.append({"name": f"tile{k}", "shape": {"type": "box", "size": ["20 cm", "20 cm", "2 cm"]}, "material": "G4_POLYSTYRENE", "parent": "frame",
                     "position": [f"{x} cm", f"{y} cm", 0], "sensitive": True})
    return {"name": "h10", "world": AIR("1 m", "1 m", "1.2 m"), "volumes": vols,
            "source": {"particle": "mu-", "energy": "3 GeV", "position": [0, 0, "-50 cm"], "direction": [0, 0, 1], "position_sigma": ["10 cm", "10 cm", 0]},
            "physics": PHYS}
task("h10_tile_frame", (
 "A steel (G4_Fe) frame plate is 50 cm x 50 cm in x and y and 2 cm thick in z, centred at the origin. It has four square openings, each holding a plastic "
 "scintillator tile (G4_POLYSTYRENE) 20 cm x 20 cm x 2 cm that fills its opening completely. The tile centres are at (x, y) = (-11, -11), (-11, 11), (11, -11) and (11, 11) cm, at z = 0. "
 "Negative muons (mu-) of 3 GeV start at (0, 0, -50 cm) and travel along +z, with a Gaussian beam spot of sigma 10 cm in x and in y. "
 "Simulate at least 5000 events. What is the mean total energy deposited in the four tiles per event? Give it in MeV."),
 h10(), 5000, 50000, ("mean",), "MeV")

# H11 tungsten collimator with a conical bore and a NaI disc behind it
def h11():
    return {"name": "h11", "world": AIR("40 cm", "40 cm", "60 cm"), "volumes": [
        {"name": "coll", "shape": {"type": "cone", "rmin1": "0.2 cm", "rmax1": "5 cm", "rmin2": "1 cm", "rmax2": "5 cm", "length": "10 cm"},
         "material": "G4_W", "position": [0, 0, "5 cm"]},
        {"name": "nai", "shape": {"type": "tube", "rmax": "5 cm", "length": "2 cm"}, "material": "G4_SODIUM_IODIDE", "position": [0, 0, "11 cm"], "sensitive": True}],
        "source": {"particle": "gamma", "energy": "1 MeV", "position": [0, 0, "-1 cm"], "direction": [0, 0, 1], "angle_sigma": "0.05 rad"},
        "physics": PHYS}
task("h11_collimator", (
 "A tungsten (G4_W) collimator is a cylinder of outer radius 5 cm and length 10 cm along z, with faces at z = 0 and z = 10 cm. "
 "It has a conical bore along its axis whose radius grows linearly from 0.2 cm at z = 0 to 1.0 cm at z = 10 cm; the bore is filled with air. "
 "Directly behind it is a sodium iodide (G4_SODIUM_IODIDE) disc of radius 5 cm and thickness 2 cm, with its front face at z = 10 cm. "
 "Gamma rays of 1 MeV start at (0, 0, -1 cm) travelling along +z with a Gaussian angular spread about the +z direction: "
 "the angles a and b of the direction to the z axis in the xz and yz planes are drawn independently from a Gaussian of mean 0 and sigma 0.05 rad, "
 "and the direction is proportional to (tan a, tan b, 1). "
 "Simulate at least 50000 events. What is the mean energy deposited in the sodium iodide disc per event? Give it in keV."),
 h11(), 50000, 200000, ("mean",), "keV", 1000.0)

# H12 water pipe inside aluminium inside lead
def h12():
    return {"name": "h12", "world": AIR("60 cm", "60 cm", "80 cm"), "volumes": [
        {"name": "water", "shape": {"type": "tube", "rmax": "2.5 cm", "length": "50 cm"}, "material": "G4_WATER", "position": [0, 0, 0], "sensitive": True},
        {"name": "al", "shape": {"type": "tube", "rmin": "2.5 cm", "rmax": "3 cm", "length": "50 cm"}, "material": "G4_Al", "position": [0, 0, 0]},
        {"name": "pb", "shape": {"type": "tube", "rmin": "3 cm", "rmax": "3.5 cm", "length": "50 cm"}, "material": "G4_Pb", "position": [0, 0, 0]}],
        "source": {"particle": "gamma", "energy": "1 MeV", "position": ["-20 cm", 0, 0], "direction": [1, 0, 0], "position_sigma": [0, "0.5 cm", "0.5 cm"]},
        "physics": PHYS}
task("h12_water_pipe", (
 "A water-filled pipe lies along z, centred at the origin, 50 cm long. The water (G4_WATER) fills radius 0 to 2.5 cm, the aluminium (G4_Al) pipe wall runs "
 "from 2.5 cm to 3.0 cm, and a lead (G4_Pb) jacket covers the pipe from 3.0 cm to 3.5 cm, each layer directly against the next. "
 "Gamma rays of 1 MeV start at (-20 cm, 0, 0) and travel along +x, with a Gaussian beam spot of sigma 0.5 cm in y and in z. "
 "Simulate at least 50000 events. What is the mean energy deposited in the water per event? Give it in keV."),
 h12(), 50000, 200000, ("mean",), "keV", 1000.0)

if __name__ == "__main__":
    only = sys.argv[3:]  # optional subset
    keys_path = HERE / "keys_h.json"
    keys = json.loads(keys_path.read_text()) if keys_path.exists() else {}
    for name, t in T.items():
        rep = validate(t["spec"])
        assert not rep.errors, (name, [(i.code, i.message) for i in rep.errors])
        if (only and name not in only) or name in keys:
            continue
        spec = json.loads(json.dumps(t["spec"])); spec["run"] = {"events": t["n_key"], "seed": 7}
        r = runner.run(spec, native_overlap_check=False)
        assert r["state"] == "completed", (name, r)
        e = pq.read_table(pathlib.Path(r["run_dir"]) / "events.parquet").to_pandas()["edep_total_MeV"].to_numpy()
        kind = t["obs"]
        if kind[0] == "frac_ge":
            x = (e >= kind[1]).astype(float)
        elif kind[0] in ("mean_per", "median_per"):
            x = e / kind[1]
        else:
            x = e
        if kind[0].startswith("median"):
            # spread of the median of n_min events, from 400 subsamples of the key run without replacement
            rng = np.random.default_rng(11)
            key = float(np.median(x)) * t["scale"]
            sub = [np.median(rng.choice(x, t["n_min"], replace=False)) for _ in range(400)]
            rel_min = float(np.std(sub, ddof=1)) * t["scale"] / abs(key); rel_key = rel_min * np.sqrt(t["n_min"] / len(x))
        else:
            key = float(x.mean()) * t["scale"]; sd = float(x.std(ddof=1)) * t["scale"]
            rel_min = sd / np.sqrt(t["n_min"]) / abs(key); rel_key = sd / np.sqrt(len(x)) / abs(key)
        keys[name] = {"key": key, "rel_err_key": rel_key, "rel_err_at_min": rel_min, "rel_tol": max(0.03, round(4 * rel_min + 0.0049, 2)),
                      "n_key": len(x), "run_dir": r["run_dir"]}
        keys_path.write_text(json.dumps(keys, indent=1)); print(name, keys[name], flush=True)
    print("keys done", len(keys), flush=True)

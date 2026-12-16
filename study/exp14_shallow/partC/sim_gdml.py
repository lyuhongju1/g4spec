"""Exp 14 Part C: simulate a published GDML geometry (or a corrected copy) and score the energy deposit per event.

Usage: sim_gdml.py <case: lariat|moller> <file.gdml> <events> <seed> <out.json>

Run from the directory that holds the GDML file (MOLLER's file includes others by relative path), with python -I and
stdout/stderr redirected to a log file: Geant4 prints its exceptions (navigation warnings included) there, and
analyze_c.py counts them from that file.

Physics FTFP_BERT, default production cut (0.7 mm), serial run manager, no magnetic field, Geant4's overlap check off
(the published geometry is simulated as it is). Scoring by Geant4's own G4PSEnergyDeposit (depth 0) on the scored
logical volumes.

Sources (chosen before any run and stated in RESULTS_C.md):
- lariat: cosmic-like mu-, kinetic energy 4 GeV, zenith angle from dN/dcos(theta) ~ cos^2(theta), uniform azimuth.
  A target point is drawn uniformly in the box of volTPC (global x -8.0..491.7, y -250..250, z -50..950 mm) and the
  muon starts on the plane y = +1900 mm (inside the air of the detector enclosure) on the line through that point;
  start points outside |x| < 3400, |z| < 10000 mm are redrawn. Scored: volTPCActive.
- moller: e-, 11 GeV, along +z on the beam axis, starting at z = -6000 mm (vacuum of the upstream target beam pipe,
  1.1 m upstream of the LH2 cell). Scored: logicDriftpipe_end and DSpipeNeck_log (the two overlapping sections).
"""
import ctypes, json, math, sys, time

if sys.platform == "win32":  # below-normal priority, as exp14_shallow/lowprio.py
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
case, gdml, nev, seed, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
import geant4_pybind as g4  # noqa: E402

SCORED = {"lariat": ["volTPCActive"], "moller": ["logicDriftpipe_end", "DSpipeNeck_log"]}[case]
KEEP = []
t_wall0, t_cpu0 = time.perf_counter(), time.process_time()

engine = g4.MixMaxRng(); KEEP.append(engine)
g4.G4Random.setTheEngine(engine)
g4.G4Random.setTheSeed(seed)
g4.G4UnitDefinition.GetValueOf("mm")
_INCH = g4.G4UnitDefinition("inch", "in", "Length", 25.4 * g4.mm)  # remoll defines this unit; unused by LArIAT


class Detector(g4.G4VUserDetectorConstruction):
    def __init__(self):
        super().__init__()
        self.parser = g4.G4GDMLParser(); self.collections = []

    def Construct(self):
        self.parser.SetOverlapCheck(False)
        self.parser.Read(gdml, False)
        return self.parser.GetWorldVolume()

    def ConstructSDandField(self):
        sdm = g4.G4SDManager.GetSDMpointer()
        for name in SCORED:
            lv = self.parser.GetVolume(name)
            if lv is None:
                raise SystemExit(f"scored volume {name} not found")
            det = g4.G4MultiFunctionalDetector("c_" + name)
            ps = g4.G4PSEnergyDeposit("edep", 0)
            det.RegisterPrimitive(ps); sdm.AddNewDetector(det); lv.SetSensitiveDetector(det)
            KEEP.extend([det, ps]); self.collections.append(f"c_{name}/edep")


class Generator(g4.G4VUserPrimaryGeneratorAction):
    def __init__(self):
        super().__init__()
        self.gun = g4.G4ParticleGun(1)
        table = g4.G4ParticleTable.GetParticleTable()
        if case == "lariat":
            self.gun.SetParticleDefinition(table.FindParticle("mu-"))
            self.gun.SetParticleEnergy(4 * g4.GeV)
        else:
            self.gun.SetParticleDefinition(table.FindParticle("e-"))
            self.gun.SetParticleEnergy(11 * g4.GeV)
            self.gun.SetParticlePosition(g4.G4ThreeVector(0, 0, -6000 * g4.mm))
            self.gun.SetParticleMomentumDirection(g4.G4ThreeVector(0, 0, 1))

    def GeneratePrimaries(self, event):
        if case == "lariat":
            U = g4.G4UniformRand
            while True:
                tx, ty, tz = -8.0 + 499.7 * U(), -250 + 500 * U(), -50 + 1000 * U()
                ct = U() ** (1.0 / 3.0)            # dN/dcos ~ cos^2 -> cos^3 uniform
                st = math.sqrt(max(0.0, 1 - ct * ct)); ph = 2 * math.pi * U()
                d = (st * math.cos(ph), -ct, st * math.sin(ph))
                s = (1900.0 - ty) / ct
                x0, z0 = tx - s * d[0], tz - s * d[2]
                if abs(x0) < 3400 and abs(z0) < 10000:
                    break
            self.gun.SetParticlePosition(g4.G4ThreeVector(x0 * g4.mm, 1900.0 * g4.mm, z0 * g4.mm))
            self.gun.SetParticleMomentumDirection(g4.G4ThreeVector(*d))
        self.gun.GeneratePrimaryVertex(event)


EDEP = {n: [] for n in SCORED}


class EventAction(g4.G4UserEventAction):
    def __init__(self, det):
        super().__init__(); self.det = det; self.ids = None

    def EndOfEventAction(self, event):
        if self.ids is None:
            sdm = g4.G4SDManager.GetSDMpointer()
            self.ids = [sdm.GetCollectionID(c) for c in self.det.collections]
        hce = event.GetHCofThisEvent()
        for name, cid in zip(SCORED, self.ids):
            tot = 0.0
            if hce is not None:
                hc = hce.GetHC(cid)
                if hc is not None:
                    for _k, v in hc:
                        tot += float(v)
            EDEP[name].append(tot / g4.MeV)
        n = event.GetEventID() + 1
        if n % max(1, nev // 20) == 0:
            print(f"@@PROGRESS {n} {time.process_time() - t_cpu0:.1f}", flush=True)


class Actions(g4.G4VUserActionInitialization):
    def __init__(self, det):
        super().__init__(); self.det = det

    def Build(self):
        gen, ev = Generator(), EventAction(self.det); KEEP.extend([gen, ev])
        self.SetUserAction(gen); self.SetUserAction(ev)


rm = g4.G4RunManagerFactory.CreateRunManager(g4.G4RunManagerType.Serial)
det = Detector(); rm.SetUserInitialization(det)
phys = g4.FTFP_BERT(); phys.SetVerboseLevel(0); rm.SetUserInitialization(phys)
ui = g4.G4UImanager.GetUIpointer()
for c in ("/process/em/verbose 0", "/process/had/verbose 0"):
    ui.ApplyCommand(c)
act = Actions(det); rm.SetUserInitialization(act)
KEEP.extend([det, phys, act, rm])
rm.SetVerboseLevel(0); rm.Initialize()
for c in ("/run/verbose 0", "/event/verbose 0", "/tracking/verbose 0"):
    ui.ApplyCommand(c)
t_init = time.process_time() - t_cpu0
print("@@BEAMON", flush=True)
rm.BeamOn(nev)
cpu = time.process_time() - t_cpu0
res = {"case": case, "gdml": gdml, "events_requested": nev, "seed": seed, "n": len(EDEP[SCORED[0]]),
       "cpu_s": round(cpu, 2), "cpu_init_s": round(t_init, 2), "wall_s": round(time.perf_counter() - t_wall0, 2),
       "edep": {**{f"edep_{k}_MeV": v for k, v in EDEP.items()},
                "edep_total_MeV": [sum(x) for x in zip(*EDEP.values())]}}
with open(out, "w") as fh:
    json.dump(res, fh)
print(f"@@DONE n={res['n']} cpu_s={cpu:.1f} init_s={t_init:.1f}", flush=True)

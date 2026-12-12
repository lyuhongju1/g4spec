"""Exp 2: the sampling-calorimeter example written directly against geant4-pybind, without g4spec.

Geometry by G4PVPlacement (no GDML), NIST materials, a Python sensitive detector summing
step energy deposits per scintillator layer (no G4PSEnergyDeposit). Same physics list
(FTFP_BERT), cut (0.7 mm), gun and layout as src/g4spec/examples/sampling_calorimeter.yaml.
Usage: python handwritten.py <events> <seed> <out.npz>
"""
import sys, time
import numpy as np
import geant4_pybind as g4

N, SEED, OUT = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
mm = g4.mm; LAYERS = 50; PITCH = 6 * mm

class SD(g4.G4VSensitiveDetector):
    def __init__(self, name):
        super().__init__(name); self.edep = np.zeros(LAYERS)
    def ProcessHits(self, step, history):
        e = step.GetTotalEnergyDeposit()
        if e > 0:
            self.edep[step.GetPreStepPoint().GetTouchable().GetCopyNumber()] += e
        return True

class Detector(g4.G4VUserDetectorConstruction):
    def Construct(self):
        nist = g4.G4NistManager.Instance()
        air, pb, ps = (nist.FindOrBuildMaterial(n) for n in ("G4_AIR", "G4_Pb", "G4_POLYSTYRENE"))
        self.keep = []
        wbox = g4.G4Box("World", 0.5 * 1000 * mm, 0.5 * 1000 * mm, 0.5 * 1000 * mm)
        wlv = g4.G4LogicalVolume(wbox, air, "World")
        wpv = g4.G4PVPlacement(None, g4.G4ThreeVector(), wlv, "World", None, False, 0)
        abox = g4.G4Box("Abs", 100 * mm, 100 * mm, 1 * mm); alv = g4.G4LogicalVolume(abox, pb, "Abs")
        sbox = g4.G4Box("Sci", 100 * mm, 100 * mm, 2 * mm); slv = g4.G4LogicalVolume(sbox, ps, "Sci")
        self.slv = slv
        for k in range(LAYERS):
            self.keep.append(g4.G4PVPlacement(None, g4.G4ThreeVector(0, 0, 1 * mm + k * PITCH), alv, "Abs", wlv, False, k))
            self.keep.append(g4.G4PVPlacement(None, g4.G4ThreeVector(0, 0, 4 * mm + k * PITCH), slv, "Sci", wlv, False, k))
        self.keep += [wbox, wlv, abox, alv, sbox, slv]
        return wpv
    def ConstructSDandField(self):
        self.sd = SD("sci"); g4.G4SDManager.GetSDMpointer().AddNewDetector(self.sd)
        self.slv.SetSensitiveDetector(self.sd)

class Gen(g4.G4VUserPrimaryGeneratorAction):
    def __init__(self):
        super().__init__(); self.gun = g4.G4ParticleGun(1)
        self.gun.SetParticleDefinition(g4.G4ParticleTable.GetParticleTable().FindParticle("e-"))
        self.gun.SetParticleEnergy(1000 * g4.MeV)
        self.gun.SetParticlePosition(g4.G4ThreeVector(0, 0, -100 * mm))
        self.gun.SetParticleMomentumDirection(g4.G4ThreeVector(0, 0, 1))
    def GeneratePrimaries(self, event):
        self.gun.GeneratePrimaryVertex(event)

rows = []
class Ev(g4.G4UserEventAction):
    def BeginOfEventAction(self, event):
        det.sd.edep[:] = 0
    def EndOfEventAction(self, event):
        rows.append(det.sd.edep.copy())

class Actions(g4.G4VUserActionInitialization):
    def Build(self):
        self.SetUserAction(Gen()); self.SetUserAction(Ev())

g4.HepRandom.setTheSeed(SEED)
rm = g4.G4RunManagerFactory.CreateRunManager(g4.G4RunManagerType.Serial)
det = Detector(); rm.SetUserInitialization(det)
phys = g4.FTFP_BERT(); rm.SetUserInitialization(phys)
ui = g4.G4UImanager.GetUIpointer()
ui.ApplyCommand("/run/setCut 0.7 mm")
act = Actions(); rm.SetUserInitialization(act)
rm.SetVerboseLevel(0); rm.Initialize()
for c in ("/run/verbose 0", "/event/verbose 0", "/tracking/verbose 0", "/process/em/verbose 0", "/process/had/verbose 0"):
    ui.ApplyCommand(c)
t0 = time.perf_counter(); rm.BeamOn(N); dt = time.perf_counter() - t0
np.savez(OUT, layers=np.array(rows), loop_s=dt)
print(f"RESULT events={len(rows)} loop_s={dt:.2f} mean={np.array(rows).sum(1).mean():.3f}", flush=True)

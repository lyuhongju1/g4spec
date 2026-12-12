"""Exp 9 reference for the B1 task (Geant4 basic example B1, exactly as in its source; not expressible in g4spec
because the beam is spread uniformly over a square). Written directly against geant4-pybind.

Usage: b1_ref.py <events> <seed> <out.json>
Geometry (examples/basic/B1, v11.3.0): air world 24 x 24 x 36 cm; water envelope 20 x 20 x 30 cm at the origin;
Shape1 G4Cons (A-150 tissue) rmin/rmax -z 0/2 cm, +z 0/4 cm, half-length 3 cm, at (0, 2, -7) cm;
Shape2 G4Trd (compact bone) full x 12/12 cm, full y 10/16 cm, full z 6 cm, at (0, -1, 7) cm.
Gun: 6 MeV gamma along +z from z = -15 cm, x and y uniform in [-8, 8] cm. Physics QBBC, default cut 0.7 mm.
Scored: mean energy deposited in Shape2 per primary photon (MeV).
"""
import json, sys, time
import numpy as np
import geant4_pybind as g4

N, SEED, OUT = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
cm = g4.cm


class SD(g4.G4VSensitiveDetector):
    def __init__(self, name):
        super().__init__(name); self.edep = 0.0

    def ProcessHits(self, step, history):
        self.edep += step.GetTotalEnergyDeposit()
        return True


class Detector(g4.G4VUserDetectorConstruction):
    def Construct(self):
        nist = g4.G4NistManager.Instance(); self.keep = []
        air, water = nist.FindOrBuildMaterial("G4_AIR"), nist.FindOrBuildMaterial("G4_WATER")
        a150, bone = nist.FindOrBuildMaterial("G4_A-150_TISSUE"), nist.FindOrBuildMaterial("G4_BONE_COMPACT_ICRU")
        wbox = g4.G4Box("World", 12 * cm, 12 * cm, 18 * cm); wlv = g4.G4LogicalVolume(wbox, air, "World")
        wpv = g4.G4PVPlacement(None, g4.G4ThreeVector(), wlv, "World", None, False, 0, True)
        ebox = g4.G4Box("Envelope", 10 * cm, 10 * cm, 15 * cm); elv = g4.G4LogicalVolume(ebox, water, "Envelope")
        epv = g4.G4PVPlacement(None, g4.G4ThreeVector(), elv, "Envelope", wlv, False, 0, True)
        s1 = g4.G4Cons("Shape1", 0, 2 * cm, 0, 4 * cm, 3 * cm, 0, 360 * g4.deg); l1 = g4.G4LogicalVolume(s1, a150, "Shape1")
        p1 = g4.G4PVPlacement(None, g4.G4ThreeVector(0, 2 * cm, -7 * cm), l1, "Shape1", elv, False, 0, True)
        s2 = g4.G4Trd("Shape2", 6 * cm, 6 * cm, 5 * cm, 8 * cm, 3 * cm); l2 = g4.G4LogicalVolume(s2, bone, "Shape2")
        p2 = g4.G4PVPlacement(None, g4.G4ThreeVector(0, -1 * cm, 7 * cm), l2, "Shape2", elv, False, 0, True)
        self.l2 = l2; self.keep += [wbox, wlv, ebox, elv, epv, s1, l1, p1, s2, l2, p2]
        return wpv

    def ConstructSDandField(self):
        self.sd = SD("shape2"); g4.G4SDManager.GetSDMpointer().AddNewDetector(self.sd)
        self.l2.SetSensitiveDetector(self.sd)


class Gen(g4.G4VUserPrimaryGeneratorAction):
    def __init__(self):
        super().__init__(); self.gun = g4.G4ParticleGun(1)
        self.gun.SetParticleDefinition(g4.G4ParticleTable.GetParticleTable().FindParticle("gamma"))
        self.gun.SetParticleEnergy(6 * g4.MeV); self.gun.SetParticleMomentumDirection(g4.G4ThreeVector(0, 0, 1))

    def GeneratePrimaries(self, event):
        x0 = 0.8 * 20 * cm * (g4.G4UniformRand() - 0.5); y0 = 0.8 * 20 * cm * (g4.G4UniformRand() - 0.5)
        self.gun.SetParticlePosition(g4.G4ThreeVector(x0, y0, -15 * cm)); self.gun.GeneratePrimaryVertex(event)


vals = []


class Ev(g4.G4UserEventAction):
    def BeginOfEventAction(self, event):
        det.sd.edep = 0.0

    def EndOfEventAction(self, event):
        vals.append(det.sd.edep)


class Actions(g4.G4VUserActionInitialization):
    def Build(self):
        self.SetUserAction(Gen()); self.SetUserAction(Ev())


g4.HepRandom.setTheSeed(SEED)
rm = g4.G4RunManagerFactory.CreateRunManager(g4.G4RunManagerType.Serial)
det = Detector(); rm.SetUserInitialization(det)
rm.SetUserInitialization(g4.QBBC())
rm.SetUserInitialization(Actions()); rm.SetVerboseLevel(0); rm.Initialize()
ui = g4.G4UImanager.GetUIpointer()
for c in ("/run/verbose 0", "/event/verbose 0", "/tracking/verbose 0", "/process/em/verbose 0", "/process/had/verbose 0"):
    ui.ApplyCommand(c)
t0 = time.perf_counter(); rm.BeamOn(N); dt = time.perf_counter() - t0
x = np.array(vals)
json.dump({"events": len(x), "seed": SEED, "sum_MeV": float(x.sum()), "sum2": float((x ** 2).sum()), "loop_s": dt},
          open(OUT, "w"))
print(f"RESULT events={len(x)} mean={x.mean():.5f} MeV loop_s={dt:.1f}", flush=True)

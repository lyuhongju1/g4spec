"""Exp 9: check that the two magnetic-field tasks are solvable with geant4-pybind and agree with the analytic key.

Usage: field_check.py <task: mu|p> <events> <seed>
A particle starts at the origin along +z in vacuum, in a uniform field along +x filling the world; a 300 um silicon
plane (1 m x 1 m) has its front face at z = L. Prints the mean |y| of the first step that enters the plane.
"""
import sys
import numpy as np
import geant4_pybind as g4

TASK, N, SEED = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
PART, T_MEV, B_T, L_M = {"mu": ("mu-", 1000.0, 1.0, 1.0), "p": ("proton", 500.0, 0.5, 0.5)}[TASK]
m = g4.m
hits = []


class Detector(g4.G4VUserDetectorConstruction):
    def Construct(self):
        nist = g4.G4NistManager.Instance(); self.keep = []
        vac, si = nist.FindOrBuildMaterial("G4_Galactic"), nist.FindOrBuildMaterial("G4_Si")
        wbox = g4.G4Box("World", 1 * m, 1 * m, (L_M + 0.5) * m); wlv = g4.G4LogicalVolume(wbox, vac, "World")
        wpv = g4.G4PVPlacement(None, g4.G4ThreeVector(), wlv, "World", None, False, 0)
        pbox = g4.G4Box("Plane", 0.5 * m, 0.5 * m, 150 * g4.um); plv = g4.G4LogicalVolume(pbox, si, "Plane")
        ppv = g4.G4PVPlacement(None, g4.G4ThreeVector(0, 0, L_M * m + 150 * g4.um), plv, "Plane", wlv, False, 0)
        self.plv = plv; self.keep += [wbox, wlv, pbox, plv, ppv]
        return wpv

    def ConstructSDandField(self):
        self.field = g4.G4UniformMagField(g4.G4ThreeVector(B_T * g4.tesla, 0, 0))
        fm = g4.G4TransportationManager.GetTransportationManager().GetFieldManager()
        fm.SetDetectorField(self.field); fm.CreateChordFinder(self.field)


class Step(g4.G4UserSteppingAction):
    def UserSteppingAction(self, step):
        post = step.GetPostStepPoint()
        vol = post.GetTouchable().GetVolume() if post.GetTouchable() else None
        if step.GetTrack().GetParentID() == 0 and post.GetStepStatus() == g4.fGeomBoundary and \
                vol is not None and vol.GetName() == "Plane":
            hits.append(abs(post.GetPosition().y) / g4.cm)


class Gen(g4.G4VUserPrimaryGeneratorAction):
    def __init__(self):
        super().__init__(); self.gun = g4.G4ParticleGun(1)
        self.gun.SetParticleDefinition(g4.G4ParticleTable.GetParticleTable().FindParticle(PART))
        self.gun.SetParticleEnergy(T_MEV * g4.MeV); self.gun.SetParticleMomentumDirection(g4.G4ThreeVector(0, 0, 1))
        self.gun.SetParticlePosition(g4.G4ThreeVector(0, 0, 0))

    def GeneratePrimaries(self, event):
        self.gun.GeneratePrimaryVertex(event)


class Actions(g4.G4VUserActionInitialization):
    def Build(self):
        self.SetUserAction(Gen()); self.SetUserAction(Step())


g4.HepRandom.setTheSeed(SEED)
rm = g4.G4RunManagerFactory.CreateRunManager(g4.G4RunManagerType.Serial)
rm.SetUserInitialization(Detector()); rm.SetUserInitialization(g4.FTFP_BERT()); rm.SetUserInitialization(Actions())
rm.SetVerboseLevel(0); rm.Initialize(); rm.BeamOn(N)
h = np.array(hits)
print(f"RESULT task={TASK} hits={len(h)} mean_abs_y_cm={h.mean():.4f} std={h.std():.5f}", flush=True)

import numpy as np, geant4_pybind as g4
mm, MeV = g4.mm, g4.MeV
keep = []                                   # keep every Geant4 object alive, or Python frees it and Geant4 crashes

class Detector(g4.G4VUserDetectorConstruction):
    def Construct(self):
        nist = g4.G4NistManager.Instance()
        vac, mat = nist.FindOrBuildMaterial("G4_Galactic"), nist.FindOrBuildMaterial("G4_Pb")
        wbox = g4.G4Box("World", 50*mm, 50*mm, 200*mm)           # half-lengths: world is 100 x 100 x 400 mm
        wlv = g4.G4LogicalVolume(wbox, vac, "World")
        wpv = g4.G4PVPlacement(None, g4.G4ThreeVector(), wlv, "World", None, False, 0, True)
        tbox = g4.G4Box("Target", 40*mm, 40*mm, 50*mm)           # a 100 mm thick lead block
        self.tlv = g4.G4LogicalVolume(tbox, mat, "Target")
        tpv = g4.G4PVPlacement(None, g4.G4ThreeVector(0, 0, 50*mm), self.tlv, "Target", wlv, False, 0, True)
        keep.extend([wbox, wlv, wpv, tbox, self.tlv, tpv])        # last argument True = check overlaps on placement
        return wpv

class Gun(g4.G4VUserPrimaryGeneratorAction):
    def __init__(self):
        super().__init__(); self.gun = g4.G4ParticleGun(1)
        self.gun.SetParticleDefinition(g4.G4ParticleTable.GetParticleTable().FindParticle("e-"))
        self.gun.SetParticleEnergy(1000*MeV)
        self.gun.SetParticlePosition(g4.G4ThreeVector(0, 0, -10*mm))
        self.gun.SetParticleMomentumDirection(g4.G4ThreeVector(0, 0, 1))
    def GeneratePrimaries(self, event): self.gun.GeneratePrimaryVertex(event)

profile = np.zeros(40)                      # deposit in 2.5 mm depth bins of the target, summed over events
totals, current = [], [0.0]                 # deposit per event
w = 2.5*mm                                  # bin width
def add_to_profile(lo, hi, e):              # share a step's deposit among the bins it crosses, by path length
    if hi - lo < 1e-9:
        i = int(lo / w)
        if 0 <= i < len(profile): profile[i] += e
        return
    for i in range(max(int(lo / w), 0), min(int(hi / w), len(profile) - 1) + 1):
        part = min(hi, (i + 1) * w) - max(lo, i * w)
        if part > 0: profile[i] += e * part / (hi - lo)
class Step(g4.G4UserSteppingAction):
    def UserSteppingAction(self, step):
        e = step.GetTotalEnergyDeposit()
        if e > 0 and step.GetPreStepPoint().GetTouchable().GetVolume().GetName() == "Target":
            z0 = step.GetPreStepPoint().GetPosition().z    # global z (x, y, z are attributes, not methods)
            z1 = step.GetPostStepPoint().GetPosition().z    # the target spans 0 to 100 mm
            add_to_profile(min(z0, z1), max(z0, z1), e)
            current[0] += e

class Event(g4.G4UserEventAction):
    def BeginOfEventAction(self, event): current[0] = 0.0
    def EndOfEventAction(self, event): totals.append(current[0])

class Actions(g4.G4VUserActionInitialization):
    def Build(self):
        self.SetUserAction(Gun()); self.SetUserAction(Step()); self.SetUserAction(Event())

g4.HepRandom.setTheSeed(12345)
rm = g4.G4RunManagerFactory.CreateRunManager(g4.G4RunManagerType.Serial)
rm.SetUserInitialization(Detector())        # order matters: detector, physics list, then actions
rm.SetUserInitialization(g4.FTFP_BERT())
ui = g4.G4UImanager.GetUIpointer()
ui.ApplyCommand("/run/setCut 0.7 mm")
rm.SetUserInitialization(Actions())
rm.Initialize()
for c in ("/run/verbose 0", "/event/verbose 0", "/tracking/verbose 0"): ui.ApplyCommand(c)
rm.BeamOn(200)
t = np.array(totals) / MeV
print(f"{len(t)} events, mean deposit {t.mean():.1f} +- {t.std(ddof=1)/np.sqrt(len(t)):.1f} MeV")
print("depth profile [MeV/event per 2.5 mm]:", np.round(profile / len(t) / MeV, 1))

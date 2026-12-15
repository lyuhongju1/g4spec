import sys, numpy as np, geant4_pybind as g4
mm, MeV, cm = g4.mm, g4.MeV, g4.cm
MODE, MAT, T, THICK, HALFW, NEV, BIN = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5]), int(sys.argv[6]), float(sys.argv[7])
keep=[]
nb=int(round(THICK*cm/(BIN*mm))); profile=np.zeros(nb)
class Det(g4.G4VUserDetectorConstruction):
    def Construct(self):
        n=g4.G4NistManager.Instance(); vac=n.FindOrBuildMaterial("G4_Galactic"); m=n.FindOrBuildMaterial(MAT)
        wb=g4.G4Box("World",HALFW*cm*1.2,HALFW*cm*1.2,THICK*cm+5*cm); wl=g4.G4LogicalVolume(wb,vac,"World"); wp=g4.G4PVPlacement(None,g4.G4ThreeVector(),wl,"World",None,False,0,True)
        tb=g4.G4Box("Target",HALFW*cm,HALFW*cm,THICK*cm/2); tl=g4.G4LogicalVolume(tb,m,"Target"); tp=g4.G4PVPlacement(None,g4.G4ThreeVector(0,0,THICK*cm/2),tl,"Target",wl,False,0,True)
        keep.extend([wb,wl,wp,tb,tl,tp]); return wp
class Gun(g4.G4VUserPrimaryGeneratorAction):
    def __init__(self):
        super().__init__(); self.g=g4.G4ParticleGun(1)
        self.g.SetParticleDefinition(g4.G4ParticleTable.GetParticleTable().FindParticle(sys.argv[8] if len(sys.argv)>8 else "proton")); self.g.SetParticleEnergy(T*MeV)
        self.g.SetParticlePosition(g4.G4ThreeVector(0,0,-1*cm)); self.g.SetParticleMomentumDirection(g4.G4ThreeVector(0,0,1))
    def GeneratePrimaries(self,e): self.g.GeneratePrimaryVertex(e)
w=BIN*mm
def add(z0,z1,e):
    if MODE=="mid":
        i=int(0.5*(z0+z1)/w)
        if 0<=i<nb: profile[i]+=e
        return
    lo,hi=min(z0,z1),max(z0,z1)
    if hi-lo<1e-12:
        i=int(lo/w)
        if 0<=i<nb: profile[i]+=e
        return
    for i in range(max(int(lo/w),0),min(int(hi/w),nb-1)+1):
        ov=min(hi,(i+1)*w)-max(lo,i*w)
        if ov>0: profile[i]+=e*ov/(hi-lo)
class Step(g4.G4UserSteppingAction):
    def UserSteppingAction(self,s):
        e=s.GetTotalEnergyDeposit()
        if e>0 and s.GetPreStepPoint().GetTouchable().GetVolume().GetName()=="Target":
            add(s.GetPreStepPoint().GetPosition().z, s.GetPostStepPoint().GetPosition().z, e)
class Act(g4.G4VUserActionInitialization):
    def Build(self): self.SetUserAction(Gun()); self.SetUserAction(Step())
g4.HepRandom.setTheSeed(12345)
rm=g4.G4RunManagerFactory.CreateRunManager(g4.G4RunManagerType.Serial)
rm.SetUserInitialization(Det()); rm.SetUserInitialization(g4.FTFP_BERT())
ui=g4.G4UImanager.GetUIpointer(); ui.ApplyCommand("/run/setCut 0.7 mm"); rm.SetUserInitialization(Act()); rm.Initialize()
for c in ("/run/verbose 0","/event/verbose 0","/tracking/verbose 0"): ui.ApplyCommand(c)
rm.BeamOn(NEV)
p=profile; k=int(np.argmax(p)); j=k+np.argmax(p[k:]<0.8*p[k])
# linear interpolation of the 80% crossing between bin centres
c=(np.arange(nb)+0.5)*w
z80=c[j-1]+(c[j]-c[j-1])*(p[j-1]-0.8*p[k])/(p[j-1]-p[j])
print(MODE, "bin", BIN, "mm  peak at", round(c[k]/cm,3), "cm  80% at", round(z80/cm,4), "cm  nonzero bins", int((p>0).sum()), "of", nb)

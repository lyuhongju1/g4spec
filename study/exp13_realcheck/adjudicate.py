"""Exp 13 adjudication: every placement involved in a finding that only one method reports is checked again by
Geant4's CheckOverlaps at 1,000,000 surface points (tolerance 0, every finding printed).
Usage: adjudicate.py <file.gdml> <volumes.json: [[mother, pv], ...]>  (prints the same @@CHECK/GeomVol1002 text)"""
import json, sys
import geant4_pybind as g4
gdml, vols = sys.argv[1], json.load(open(sys.argv[2]))
want = {(m, v) for m, v in vols}
def unique_names(world):
    """Give every placement a name unique within its mother (original name + '~' + daughter index), so that findings
    of Geant4 and g4spec can be matched placement by placement. Both scripts apply the same renaming."""
    stack, seen = [world.GetLogicalVolume()], set()
    while stack:
        lv = stack.pop(); name = str(lv.GetName())
        if name in seen:
            continue
        seen.add(name)
        for i in range(lv.GetNoDaughters()):
            pv = lv.GetDaughter(i); stack.append(pv.GetLogicalVolume())
            if "~" not in str(pv.GetName()):
                pv.SetName(f"{pv.GetName()}~{i}")


# remoll (MOLLER) defines the inch in its own code before reading its GDML; the same is done here. The unit is
# unused by every other file.
g4.G4UnitDefinition.GetValueOf("mm")  # builds the standard units table first
_INCH = g4.G4UnitDefinition("inch", "in", "Length", 25.4 * g4.mm)
parser = g4.G4GDMLParser(); parser.Read(gdml, False)
world = parser.GetWorldVolume(); unique_names(world)
stack, seen = [world.GetLogicalVolume()], set()
while stack:
    lv = stack.pop(); name = str(lv.GetName())
    if name in seen:
        continue
    seen.add(name)
    for i in range(lv.GetNoDaughters()):
        pv = lv.GetDaughter(i); stack.append(pv.GetLogicalVolume())
        key = (name, f"{pv.GetName()}#{pv.GetCopyNo()}")
        if key in want:
            print(f"@@CHECK {name} {key[1]}", flush=True)
            pv.CheckOverlaps(1000000, 0.0, False, 1000000)
print("RESULT adjudicated", len(want))

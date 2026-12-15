"""Exp 13: Geant4's own overlap check on a published GDML geometry.

Usage: g4_on_gdml.py <file.gdml> <resolution> <out.json>

As exp1_overlap/g4check.py: every daughter placement of every logical volume (each logical volume visited once) runs
G4VPhysicalVolume::CheckOverlaps(resolution, tolerance 0, verbose off, maxErr 1000000 so that every finding is printed). Geant4 prints each finding as a
GeomVol1002 warning; the depth it reports is parsed from that text, which goes to stdout and is kept beside the JSON.
Replica and parameterised placements are skipped, as Geant4's check does not apply to them in the same way.
"""
import json, pathlib, sys, time
gdml, res, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
import geant4_pybind as g4  # noqa: E402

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
world = parser.GetWorldVolume()
unique_names(world)
t0 = time.perf_counter(); bad, n, skipped = [], 0, 0
stack, seen = [world.GetLogicalVolume()], set()
while stack:
    lv = stack.pop(); name = str(lv.GetName())
    if name in seen:
        continue
    seen.add(name)
    for i in range(lv.GetNoDaughters()):
        pv = lv.GetDaughter(i); stack.append(pv.GetLogicalVolume())
        if pv.IsReplicated() or pv.IsParameterised():
            skipped += 1; continue
        n += 1
        print(f"@@CHECK {name} {pv.GetName()}#{pv.GetCopyNo()}", flush=True)
        if pv.CheckOverlaps(res, 0.0, False, 1000000):
            bad.append({"mother": name, "volume": f"{pv.GetName()}#{pv.GetCopyNo()}"})
        g4.G4cout.flush() if hasattr(g4, "G4cout") else None
pathlib.Path(out).write_text(json.dumps({"file": gdml, "resolution": res, "placements": n, "skipped": skipped,
                                         "bad": bad, "check_s": round(time.perf_counter() - t0, 2)}, indent=1))
print("RESULT", n, "placements", len(bad), "flagged", round(time.perf_counter() - t0, 1), "s")

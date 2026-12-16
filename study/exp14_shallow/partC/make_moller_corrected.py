"""Exp 14 Part C: corrected copy of the MOLLER (remoll) geometry.

Usage: make_moller_corrected.py <published geometry dir> <corrected geometry dir> <edits.json>

The corrected directory is a full copy of the published one; only hybrid/hybridDaughter_unified.gdml (the file that
mollerMother.gdml includes for the hybrid region and that holds logicDownstream) is edited.

The one in-scope finding (Exp 13) is a 10 um overlap of Driftpipe_endphys (tube rmin 730.25 mm, rmax 1270 mm, the
downstream section) with DSpipeNeck_phys (tube rmin 723.9 mm, rmax 730.25 mm). The two tubes are coaxial in design
(the inner radius of one equals the outer radius of the other) and overlap along z by 25.4 mm, but Driftpipe_endphys is
placed at y = 0.01 mm, so it cuts 10 um into the neck on the -y side. The overlap is radial: a shift along z cannot
remove it, and a shift of 11 um along -y would leave a 1 um overlap on the +y side. The edit therefore moves the
downstream section by 10 um, from y = 0.01 mm to y = 0, which makes the two tubes coaxial and touching (no overlap).
"""
import hashlib, json, pathlib, sys

pub, cor, out = map(pathlib.Path, sys.argv[1:4])
rel = "hybrid/hybridDaughter_unified.gdml"
old = '<position unit="mm" name="Driftpipeend_pos" x="0" y="0.01" z="(501.453*25.4)-11287.5+(3*25.4)/2"/>'
new = '<position unit="mm" name="Driftpipeend_pos" x="0" y="0" z="(501.453*25.4)-11287.5+(3*25.4)/2"/>'
data = (pub / rel).read_bytes()  # bytes, so that line endings and everything else stay as published
assert data.count(old.encode()) == 1, "expected exactly one Driftpipeend_pos line"
(cor / rel).write_bytes(data.replace(old.encode(), new.encode()))
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
others = [p.relative_to(pub).as_posix() for p in pub.rglob("*") if p.is_file()]
same = [r for r in others if r != rel and sha(pub / r) == sha(cor / r)]
json.dump({"file": rel, "old": old, "new": new, "shift_um": 10, "direction": "-y",
           "sha256_published": sha(pub / rel), "sha256_corrected": sha(cor / rel),
           "other_files_identical": len(same), "other_files": len(others) - 1}, open(out, "w"), indent=1)
print("edited", rel, "; other files identical:", len(same), "of", len(others) - 1)

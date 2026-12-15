"""Exp 13: g4spec's own containment and overlap checks on a published GDML geometry.

Usage: g4spec_on_gdml.py <g4spec src dir> <file.gdml> <out.json> [single]

With "single" every placement is its own group, so each overlapping pair is reported on its own (the comparison
with Geant4 uses this mode).

Geant4's G4GDMLParser reads the file, so g4spec sees exactly the volume tree Geant4 builds. Every logical volume that
has daughters becomes a parent node. Its daughter placements are grouped by (daughter volume, rotation) into g4spec
Placements with one translation per placement. g4spec's unchanged `_check_containment` and `_check_overlaps`
(validate.py of g4spec 0.1.1, default limits) then run on that tree. Solids outside g4spec's vocabulary are skipped and
counted: a daughter with such a solid enters no check, and the daughters of a mother with such a solid get no
containment check but still enter the overlap check among themselves. Replica and parameterised placements are skipped
and counted. Lengths in mm.
"""
import collections, json, math, pathlib, sys, time

src, gdml, out = sys.argv[1], sys.argv[2], sys.argv[3]
SINGLE = len(sys.argv) > 4 and "single" in sys.argv[4]
NOLIMITS = len(sys.argv) > 4 and "nolimits" in sys.argv[4]   # secondary variant: sampling limits lifted
sys.path.insert(0, src)
import numpy as np  # noqa: E402
import geant4_pybind as g4  # noqa: E402
from g4spec import geometry as G, validate as V  # noqa: E402
if NOLIMITS:
    V.MAX_SAMPLED_PAIRS = V.MAX_REFINED_PAIRS = 10**9; V.MAX_REFINED_COPIES = 10**6; V.MAX_CANDIDATE_PAIRS = 10**10

TWO_PI = 2 * math.pi


def convert(s):
    """g4spec solid for a Geant4 solid, or None with the reason."""
    t = str(s.GetEntityType())
    if t == "G4Box":
        return G.BoxSolid([2 * s.GetXHalfLength(), 2 * s.GetYHalfLength(), 2 * s.GetZHalfLength()]), t
    if t == "G4Tubs":
        dphi = s.GetDeltaPhiAngle()
        return G.TubeSolid(s.GetOuterRadius(), s.GetInnerRadius(), 2 * s.GetZHalfLength(), s.GetStartPhiAngle(),
                           min(dphi, TWO_PI)), t
    if t == "G4Orb":
        return G.SphereSolid(s.GetRadius(), 0.0), t
    if t == "G4Sphere":
        if s.GetDeltaPhiAngle() >= TWO_PI - 1e-12 and s.GetStartThetaAngle() <= 1e-12 and \
                s.GetDeltaThetaAngle() >= math.pi - 1e-12:
            return G.SphereSolid(s.GetOuterRadius(), s.GetInnerRadius()), t
        return None, t + " (partial angles)"
    if t == "G4Cons":
        if s.GetDeltaPhiAngle() >= TWO_PI - 1e-12:
            return G.ConeSolid(s.GetOuterRadiusMinusZ(), s.GetOuterRadiusPlusZ(), s.GetInnerRadiusMinusZ(),
                               s.GetInnerRadiusPlusZ(), 2 * s.GetZHalfLength()), t
        return None, t + " (phi segment)"
    if t == "G4Trd":
        return G.TrdSolid(2 * s.GetXHalfLength1(), 2 * s.GetXHalfLength2(), 2 * s.GetYHalfLength1(),
                          2 * s.GetYHalfLength2(), 2 * s.GetZHalfLength()), t
    return None, t


def rot(pv):
    r = pv.GetObjectRotationValue()
    return np.array([[r.xx, r.xy, r.xz], [r.yx, r.yy, r.yz], [r.zx, r.zy, r.zz]])


def vec(v):
    return np.array([v.x, v.y, v.z])


class Model:
    def __init__(self):
        self.placements = {}


t0 = time.perf_counter()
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
stats = collections.Counter(); skipped_types = collections.Counter(); seen_types = collections.Counter()
model = Model(); members = {}
coverage = {}   # mother -> {"mother_supported": bool, "checked": [pv names], "all": [pv names]}   # group name -> list of physical-volume names, index = copy in the group
lv_seen, stack, idx = set(), [world.GetLogicalVolume()], 0
dup_lv_names = 0
while stack:
    lv = stack.pop(); lname = str(lv.GetName())
    if lname in lv_seen:
        continue
    lv_seen.add(lname)
    nd = lv.GetNoDaughters()
    for i in range(nd):
        stack.append(lv.GetDaughter(i).GetLogicalVolume())
    if nd == 0:
        continue
    msolid, mtype = convert(lv.GetSolid())
    seen_types[mtype] += 0
    node = f"LV:{lname}"
    model.placements[node] = G.Placement(node, -1, None, msolid if msolid else G.BoxSolid([1, 1, 1]), "", False,
                                         np.eye(3), np.zeros((1, 3)))
    if msolid is None:
        stats["mothers_unsupported"] += 1
    groups = collections.OrderedDict()
    cov = coverage.setdefault(lname, {"mother_supported": msolid is not None, "mother_type": mtype, "checked": [], "all": []})
    for i in range(nd):
        pv = lv.GetDaughter(i); stats["placements"] += 1
        cov["all"].append(f"{pv.GetName()}#{pv.GetCopyNo()}")
        if pv.IsReplicated() or pv.IsParameterised():
            stats["skipped_replica_or_param"] += 1; continue
        dl = pv.GetLogicalVolume(); dsolid, dtype = convert(dl.GetSolid()); seen_types[dtype] += 1
        if dsolid is None:
            stats["skipped_unsupported_solid"] += 1; skipped_types[dtype] += 1; continue
        stats["placements_checked_overlap"] += 1
        cov["checked"].append(f"{pv.GetName()}#{pv.GetCopyNo()}")
        if msolid is not None:
            stats["placements_checked_containment"] += 1
        r = rot(pv); key = (str(dl.GetName()), i if SINGLE else tuple(np.round(r, 12).ravel()))
        g = groups.setdefault(key, {"solid": dsolid, "rot": r, "t": [], "pv": []})
        g["t"].append(vec(pv.GetObjectTranslation())); g["pv"].append(f"{pv.GetName()}#{pv.GetCopyNo()}")
    for k, (key, g) in enumerate(groups.items()):
        name = f"{lname}/{key[0]}/r{k}"
        pl = G.Placement(name, idx, node if msolid is not None else None, g["solid"], "", False, g["rot"],
                         np.array(g["t"])); idx += 1
        model.placements[name] = pl; model.placements[node].children.append(name); members[name] = g["pv"]
t_read = time.perf_counter() - t0
t1 = time.perf_counter()
issues = V._check_containment(model) + V._check_overlaps(model)
t_check = time.perf_counter() - t1


def pvname(group, copy):
    return members[group][copy] if group in members and 0 <= copy < len(members[group]) else f"{group}#{copy}"


found = []
for it in issues:
    d = dict(getattr(it, "data", {}) or {})
    rec = {"code": it.code, "severity": str(getattr(it, "severity", "")), "message": it.message}
    if it.code == "VOLUME_OUTSIDE_PARENT":
        rec.update(mother=d["parent"].removeprefix("LV:"), volume=pvname(d["volume"], d["worst_copy"]),
                   depth_mm=d["protrusion_mm"], n=d["copies_affected"])
    elif it.code == "VOLUME_OVERLAP":
        rec.update(mother=d["parent"].removeprefix("LV:"),
                   volumes=[pvname(d["volumes"][0], d["copies"][0]), pvname(d["volumes"][1], d["copies"][1])],
                   depth_mm=d["overlap_mm"], n=d["pairs"])
    found.append(rec)
res = {"file": gdml, "stats": dict(stats), "unique_logical_volumes": len(lv_seen),
       "skipped_solid_types": dict(skipped_types), "coverage": coverage, "solid_types": dict(seen_types), "issues": found,
       "read_s": round(t_read, 2), "check_s": round(t_check, 2),
       "limits": {k: getattr(V, k) for k in ("MAX_SAMPLED_PAIRS", "MAX_REFINED_PAIRS", "MAX_REFINED_COPIES",
                                                "MAX_CANDIDATE_PAIRS")}}
pathlib.Path(out).write_text(json.dumps(res, indent=1), encoding="utf-8")
print("RESULT", json.dumps({k: res[k] for k in ("stats", "check_s")}), len(found), "issues")

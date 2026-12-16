"""Exp 14 Part C helper. Print the placement tree of a GDML file down to a given depth, plus every placement whose
logical-volume name contains one of the given substrings (and the path to it), with global position, global direction
of the local z axis, material and bounding box. Usage: inspect_tree.py <gdml> <maxdepth> [names...]"""
import sys
import numpy as np
import geant4_pybind as g4

gdml, maxd, names = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
g4.G4UnitDefinition.GetValueOf("mm"); _INCH = g4.G4UnitDefinition("inch", "in", "Length", 25.4 * g4.mm)
p = g4.G4GDMLParser(); p.Read(gdml, False)
w = p.GetWorldVolume()


def M(r):
    v = lambda a: a() if callable(a) else a
    return np.array([[v(r.xx), v(r.xy), v(r.xz)], [v(r.yx), v(r.yy), v(r.yz)], [v(r.zx), v(r.zy), v(r.zz)]])


def V(t):
    return np.array([t.x, t.y, t.z])


def bbox(s):
    lo, hi = g4.G4ThreeVector(), g4.G4ThreeVector(); s.BoundingLimits(lo, hi)
    return f"{s.GetEntityType()} bbox[{lo.x:.3f},{lo.y:.3f},{lo.z:.3f}]..[{hi.x:.3f},{hi.y:.3f},{hi.z:.3f}]"


_cache = {}


def subtree(lv):
    k = str(lv.GetName())
    if k not in _cache:
        s = set()
        for i in range(lv.GetNoDaughters()):
            c = lv.GetDaughter(i).GetLogicalVolume(); s.add(str(c.GetName())); s |= subtree(c)
        _cache[k] = s
    return _cache[k]


def match(n):
    return any(x in n for x in names)


def walk(pv, rot, tr, d):
    lv = pv.GetLogicalVolume(); name = str(lv.GetName())
    print("  " * min(d, 12) + f"{pv.GetName()} [{name}] mat={lv.GetMaterial().GetName()} nd={lv.GetNoDaughters()} "
          f"glob=({tr[0]:.3f},{tr[1]:.3f},{tr[2]:.3f}) zaxis=({rot[0,2]:.3f},{rot[1,2]:.3f},{rot[2,2]:.3f}) {bbox(lv.GetSolid())}")
    for i in range(lv.GetNoDaughters()):
        dp = lv.GetDaughter(i); dlv = dp.GetLogicalVolume(); dn = str(dlv.GetName())
        if d + 1 > maxd and not match(dn) and not any(match(x) for x in subtree(dlv)):
            continue
        walk(dp, rot @ M(dp.GetObjectRotationValue()), tr + rot @ V(dp.GetTranslation()), d + 1)


walk(w, np.eye(3), np.zeros(3), 0)

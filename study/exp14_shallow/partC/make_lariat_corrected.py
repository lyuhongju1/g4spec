"""Exp 14 Part C: corrected copy of the LArIAT geometry (lariat.gdml).

Usage: make_lariat_corrected.py <published lariat.gdml> <findings.json> <corrected lariat.gdml> <edits.json>

<findings.json> is g4spec's list for this file from Exp 13 (exp13_realcheck/out_nolimits/g4spec_lariat_lariat.json,
1677 findings, every one confirmed by Geant4 at 1e6 points). A wire is "flagged" when any finding names it. Every
flagged wire is edited, and nothing else:

1. Wire ends. In each wire plane the wires end on the inner faces of the G10 frame (|x| = 450 mm, |z| = 200 mm in the
   plane's frame). The induction and collection wires are tilted (60 degrees to x), so the rim of a flat wire end
   reaches past the face into the frame by r*sqrt(1 - (a.n)^2) (r = 75 um wire radius, a wire axis, n face normal).
   Each such end is shortened along the wire until the rim clears the face by 1 um: by (p + 1 um)/|a.n| for a
   penetration p. This is the registered "shorten by the overlap depth plus 1 um", with the depth taken as the exact
   penetration (g4spec reports a lower bound) and converted from the face normal to the wire axis.
2. Wire planes' faces. Every wire is centred on a face of its 4 mm thick plane (local y = +-2 mm), so half of the wire
   sticks out of the plane by its radius (75 um) into the neighbouring plane, or for the shield plane into the TPC
   active volume. These findings are not wire ends; the registered text did not foresee them. Each such wire is moved
   along y toward the plane centre by 75 um + 1 um.
3. The first and last shield-plane wires are centred on the inner face of the frame side parallel to them (75 um
   overlap). They are moved away from that side by 75 um + 1 um.
The seven findings that do not involve wires (two pairs of rings, 150 and 325 um; five punch-through paddle findings,
5 to 350 mm) are left as published in both geometries.

All changes are written as new per-placement solids, volumes and positions in a copy of the file; the published file
is not touched. The script recomputes every edited wire afterwards and asserts that every face it overlapped is cleared by
at least 0.9 um and that no face is overlapped.
"""
import json, math, re, sys
import numpy as np
import geant4_pybind as g4

src, findings, dst, out = sys.argv[1:5]
EPS = 0.001  # mm, clearance
PLANES = ["volTPCPlaneCollection", "volTPCPlaneInduction", "volTPCShieldPlane"]
g4.G4UnitDefinition.GetValueOf("mm")
parser = g4.G4GDMLParser(); parser.Read(src, False)


def M(r):
    v = lambda a: a() if callable(a) else a
    return np.array([[v(r.xx), v(r.xy), v(r.xz)], [v(r.yx), v(r.yy), v(r.yz)], [v(r.zx), v(r.zy), v(r.zz)]])


issues = json.load(open(findings))["issues"]
flagged = {}
for it in issues:
    if it["mother"] not in PLANES:
        continue
    for v in ([it["volume"]] if "volume" in it else it["volumes"]):
        if "Wire" in v:
            flagged.setdefault(it["mother"], set()).add(int(re.search(r"~(\d+)#", v).group(1)))
nonwire = [it for it in issues if not any("Wire" in v for v in ([it.get("volume")] if "volume" in it else it["volumes"]) if v)]

text = open(src, "rb").read().decode("utf-8")
nl = "\r\n" if "\r\n" in text else "\n"
edits, new_solids, new_volumes = [], [], {}


def penetration(c, a, h, r, n, f):
    """max over the flat-ended cylinder of n.x, minus the face position f (positive = into the frame)."""
    s = r * math.sqrt(max(0.0, 1 - float(n @ a) ** 2))
    return max(float(n @ (c + h * a)), float(n @ (c - h * a))) + s - f, s


for plane in PLANES:
    lv = parser.GetVolume(plane)
    box = lv.GetSolid(); hy = box.GetYHalfLength()
    # inner faces of the frame (daughters named *Side*)
    xin = zin = None
    for i in range(lv.GetNoDaughters()):
        d = lv.GetDaughter(i); dn = str(d.GetLogicalVolume().GetName())
        if "Side" in dn:
            s = d.GetLogicalVolume().GetSolid(); t = d.GetTranslation()
            if abs(t.x) > 1e-6:
                xin = min(xin or 1e9, abs(t.x) - s.GetXHalfLength())
            if abs(t.z) > 1e-6:
                zin = min(zin or 1e9, abs(t.z) - s.GetZHalfLength())
    faces = [(np.array([1.0, 0, 0]), xin), (np.array([-1.0, 0, 0]), xin), (np.array([0, 0, 1.0]), zin),
             (np.array([0, 0, -1.0]), zin), (np.array([0, 1.0, 0]), hy), (np.array([0, -1.0, 0]), hy)]
    # physvol blocks of this volume in the text, in daughter order
    m = re.search(r'<volume name="%s">(.*?)</volume>' % plane, text, re.S)
    blocks = list(re.finditer(r"<physvol>.*?</physvol>", m.group(1), re.S))
    assert len(blocks) == lv.GetNoDaughters()
    for i in sorted(flagged.get(plane, ())):
        d = lv.GetDaughter(i); dlv = d.GetLogicalVolume(); sol = dlv.GetSolid()
        assert str(sol.GetEntityType()) == "G4Tubs"
        r, h = sol.GetOuterRadius(), sol.GetZHalfLength()
        t = d.GetTranslation(); c = np.array([t.x, t.y, t.z]); a = M(d.GetObjectRotationValue())[:, 2]
        trim = {+1: 0.0, -1: 0.0}; move = np.zeros(3); why = []
        for n, f in faces:
            p, s = penetration(c, a, h, r, n, f)
            if p <= 0:
                continue
            na = float(n @ a)
            if abs(na) < 1e-9:     # face parallel to the wire: move the wire off it
                move -= (p + EPS) * n; why.append(("move", n.tolist(), round(p * 1000, 3)))
            else:                  # face across the wire: shorten the end that reaches past it
                end = +1 if n @ (c + h * a) >= n @ (c - h * a) else -1
                trim[end] = max(trim[end], (p + EPS) / abs(na)); why.append(("trim", n.tolist(), round(p * 1000, 3), end))
        c2 = c + move + a * (trim[-1] - trim[+1]) / 2; h2 = h - (trim[+1] + trim[-1]) / 2
        worst = max(penetration(c2, a, h2, r, n, f)[0] for n, f in faces)
        assert worst <= 1e-9, (plane, i, worst)  # no overlap left (faces met end-on stay touching as published)
        for kind, nn, *_ in why:  # every face that was overlapped is now cleared by at least 0.9 um
            ff = dict((tuple(n.tolist()), f) for n, f in faces)[tuple(nn)]
            assert penetration(c2, a, h2, r, np.array(nn), ff)[0] <= -0.0009, (plane, i, nn)
        blk = blocks[i].group(0)
        posref = re.search(r'<positionref ref="([^"]+)"/>', blk).group(1)
        volref = re.search(r'<volumeref ref="([^"]+)"/>', blk).group(1)
        assert text.count(f'"{posref}"') == 2  # defined once, used once
        # position: rewrite the define entry (cm)
        pm = re.search(r'<position name="%s" x="[^"]*" y="[^"]*" z="[^"]*" unit="cm"/>' % re.escape(posref), text)
        text = text.replace(pm.group(0), f'<position name="{posref}" x="{float(c2[0]) / 10!r}" y="{float(c2[1]) / 10!r}" z="{float(c2[2]) / 10!r}" unit="cm"/>')
        rec = {"plane": plane, "index": i, "volume": volref, "why": why, "move_um": (move * 1000).round(3).tolist(),
               "trim_um": {"+": round(trim[+1] * 1000, 3), "-": round(trim[-1] * 1000, 3)}, "clearance_um": round(-worst * 1000, 3)}
        if trim[+1] or trim[-1]:
            tag = f"{plane.replace('volTPC', '')}_{i}"
            sname = f"{sol.GetName()}_c{tag}"; vname = f"{volref}_c{tag}"
            new_solids.append(f'    <tube name="{sname}" rmin="0" rmax="{r / 10!r}" z="{float(2 * h2) / 10!r}" startphi="0" '
                              f'deltaphi="360" aunit="deg" lunit="cm"/>')
            vm = re.search(r'<volume name="%s">(.*?)</volume>' % re.escape(volref), text, re.S)
            body = vm.group(1).replace(f'<solidref ref="{sol.GetName()}"/>', f'<solidref ref="{sname}"/>')
            assert sname in body
            new_volumes.setdefault(plane, []).append(f'    <volume name="{vname}">{body}</volume>')
            newblk = blk.replace(f'<volumeref ref="{volref}"/>', f'<volumeref ref="{vname}"/>')
            # replace this block inside this plane's volume only (blocks are unique by their positionref)
            assert text.count(blk) == 1
            text = text.replace(blk, newblk)
            rec.update(solid_new=sname, volume_new=vname, half_length_mm=[h, h2])
        edits.append(rec)

text = text.replace("  </solids>", nl.join(new_solids) + nl + "  </solids>", 1)
for plane, vols in new_volumes.items():
    anchor = f'    <volume name="{plane}">'
    assert text.count(anchor) == 1
    text = text.replace(anchor, nl.join(vols) + nl + anchor)
open(dst, "wb").write(text.encode("utf-8"))

n_trim = sum(1 for e in edits if e["trim_um"]["+"] or e["trim_um"]["-"])
n_move_y = sum(1 for e in edits if abs(e["move_um"][1]) > 0)
n_move_x = sum(1 for e in edits if abs(e["move_um"][0]) > 0 or abs(e["move_um"][2]) > 0)
summary = {"flagged_wires": sum(len(v) for v in flagged.values()), "per_plane": {k: len(v) for k, v in flagged.items()},
           "wires_shortened": n_trim, "wires_moved_in_y": n_move_y, "wires_moved_sideways": n_move_x,
           "ends_shortened": sum((e["trim_um"]["+"] > 0) + (e["trim_um"]["-"] > 0) for e in edits),
           "trim_um_range": [min(x for e in edits for x in e["trim_um"].values() if x > 0),
                             max(x for e in edits for x in e["trim_um"].values())],
           "min_clearance_um": min(e["clearance_um"] for e in edits),
           "nonwire_findings_left": [it["message"] for it in nonwire]}
json.dump({"summary": summary, "edits": edits}, open(out, "w"), indent=1)
print(json.dumps(summary, indent=1))

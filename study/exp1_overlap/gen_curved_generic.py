"""Exp 1e: curved contacts in random directions and orientations (contact point not on a hull point).
eps > 0: overlap of depth eps; eps < 0: gap. Usage: gen_curved_generic.py <repo> <out.jsonl> <n> <seed>"""
import json, math, pathlib, random, sys, time
import numpy as np
repo, out, n, seed = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
sys.path.insert(0, str(repo / "src"))
from g4spec.validate import validate
from g4spec.geometry import rotation_matrix
rng = random.Random(seed); nrng = np.random.default_rng(seed)
TOUCH = len(sys.argv) > 5 and sys.argv[5] == "touch"   # every 5th case exactly touching (eps = 0)
GEOM = {"VOLUME_OVERLAP", "VOLUME_OUTSIDE_PARENT"}
def L(x): return f"{x:.12g} mm"
def unit(v): v = np.asarray(v, float); return v / np.linalg.norm(v)
def rand_rot(): return [rng.uniform(-math.pi, math.pi), rng.uniform(-math.pi / 2, math.pi / 2), rng.uniform(-math.pi, math.pi)]
def axis_of(rot):  # world direction of a solid's local z axis under g4spec's rotation convention
    return unit(rotation_matrix(*rot) @ np.array([0.0, 0.0, 1.0]))
def perp(a):  # random unit vector perpendicular to a
    v = nrng.normal(size=3); v -= v @ a * a; return unit(v)
def base(vols):
    return {"name": "g", "world": {"material": "G4_AIR", "size": ["1.5 m", "1.5 m", "1.5 m"]}, "volumes": vols,
            "source": {"particle": "e-", "energy": "1 GeV", "position": [0, 0, "-70 cm"]}}
def vol(name, shape, pos, rot=None):
    v = {"name": name, "shape": shape, "material": "G4_Fe", "position": [L(p) for p in pos]}
    if rot is not None: v["rotation"] = [f"{r:.12g} rad" for r in rot]
    return v
def sph(r): return {"type": "sphere", "rmax": L(r)}
def tub(r, length, rmin=None):
    s = {"type": "tube", "rmax": L(r), "length": L(length)}
    if rmin: s["rmin"] = L(rmin)
    return s
def configs(eps):
    R1, R2 = rng.uniform(20, 60), rng.uniform(20, 60)
    u = unit(nrng.normal(size=3))
    yield "sphere_sphere_rand", base([vol("a", sph(R1), (0, 0, 0)), vol("b", sph(R2), (R1 + R2 - eps) * u)])
    rot = rand_rot(); ax = axis_of(rot); p = perp(ax)
    yield "sphere_tube_side", base([vol("t", tub(R1, 300), (0, 0, 0), rot), vol("s", sph(R2), (R1 + R2 - eps) * p)])
    rot = rand_rot(); ax = axis_of(rot); p = perp(ax)
    yield "parallel_cyl_rot", base([vol("a", tub(R1, 200), (0, 0, 0), rot), vol("b", tub(R2, 200), (R1 + R2 - eps) * p, rot)])
    # crossed cylinders: a along ax_a, b along ax_b (perpendicular), axes separated by R1+R2-eps along the common normal
    rot_a = rand_rot(); ax_a = axis_of(rot_a); ax_b = perp(ax_a); nrm = unit(np.cross(ax_a, ax_b))
    rot_b = euler_zyx(np.column_stack([nrm, unit(np.cross(ax_b, nrm)), ax_b]))
    assert np.allclose(axis_of(rot_b), ax_b, atol=1e-9)
    yield "crossed_cyl", base([vol("a", tub(R1, 300), (0, 0, 0), rot_a), vol("b", tub(R2, 300), (R1 + R2 - eps) * nrm, rot_b)])
    # ball against the inner wall of a rotated ring, random direction perpendicular to the ring axis
    rin = rng.uniform(30, 60); rb = rin * rng.uniform(0.2, 0.45)
    rot = rand_rot(); ax = axis_of(rot); p = perp(ax)
    yield "ball_in_ring_rand", base([vol("ring", tub(rin + 30, 300, rmin=rin), (0, 0, 0), rot), vol("ball", sph(rb), (rin - rb + eps) * p)])
    # daughter sphere inside a rotated mother tube, pushed against the side wall in a random direction
    rot = rand_rot(); ax = axis_of(rot); p = perp(ax); rm_ = rng.uniform(30, 60); rd = rm_ * rng.uniform(0.2, 0.45)
    m = vol("mother", tub(rm_, 300), (0, 0, 0), rot)
    local = np.asarray(rotation_matrix(*rot)).T @ ((rm_ - rd + eps) * p)   # daughter position in the mother's frame
    d = vol("d", sph(rd), local); d["parent"] = "mother"
    yield "daughter_sphere_in_tube_rand", base([m, d])

def euler_zyx(M):
    """(rx, ry, rz) with rotation_matrix(rx, ry, rz) == M, for M = Rz Ry Rx."""
    ry = -math.asin(max(-1.0, min(1.0, M[2, 0])))
    rx = math.atan2(M[2, 1], M[2, 2]); rz = math.atan2(M[1, 0], M[0, 0])
    return [rx, ry, rz]

with out.open("w") as fh:
    for i in range(n):
        eps = 0.0 if TOUCH and i % 5 == 0 else 10 ** rng.uniform(-3, 0) * rng.choice([-1, 1])
        for cfg, spec in configs(eps):
            t0 = time.perf_counter(); rep = validate(spec); dt = time.perf_counter() - t0
            assert rep.spec is not None, (cfg, [x.message for x in rep.issues])
            codes = sorted({x.code for x in rep.issues if x.severity == "error"})
            fh.write(json.dumps({"id": f"{cfg}-{i:03d}", "base": cfg, "mutation": {"kind": cfg, "eps_mm": eps}, "spec": spec,
                                 "truth": eps > 0, "g4spec_errors": codes, "g4spec_geom": bool(GEOM & set(codes)),
                                 "validate_s": dt}) + chr(10))
print("done")

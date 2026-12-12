"""Exp 1d: curved-solid contacts with analytically known overlap depth eps (eps > 0: overlap; eps < 0: gap).
Usage: gen_curved.py <repo> <out.jsonl> <n_per_config> <seed>"""
import json, math, pathlib, random, sys, time
repo, out, n, seed = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
sys.path.insert(0, str(repo / "src"))
from g4spec.validate import validate
rng = random.Random(seed)
GEOM = {"VOLUME_OVERLAP", "VOLUME_OUTSIDE_PARENT"}
def L(x): return f"{x:.9g} mm"
def base(vols):
    return {"name": "c", "world": {"material": "G4_AIR", "size": ["1 m", "1 m", "1 m"]}, "volumes": vols,
            "source": {"particle": "e-", "energy": "1 GeV", "position": [0, 0, "-45 cm"]}}
def tube(name, rmax, length, pos, rmin=None, rot=None, parent=None):
    s = {"type": "tube", "rmax": L(rmax), "length": L(length)}
    if rmin: s["rmin"] = L(rmin)
    v = {"name": name, "shape": s, "material": "G4_Fe", "position": [L(p) for p in pos]}
    if rot: v["rotation"] = rot
    if parent: v["parent"] = parent
    return v
def sphere(name, rmax, pos): return {"name": name, "shape": {"type": "sphere", "rmax": L(rmax)}, "material": "G4_Fe", "position": [L(p) for p in pos]}
def configs(eps):
    R1, R2 = rng.uniform(20, 60), rng.uniform(20, 60)
    yield "sphere_sphere", base([sphere("a", R1, (0, 0, 0)), sphere("b", R2, (R1 + R2 - eps, 0, 0))])
    yield "cyl_side_by_side", base([tube("a", R1, 100, (0, 0, 0)), tube("b", R2, 100, (R1 + R2 - eps, 0, 0))])
    rin = rng.uniform(20, 50)
    yield "tube_in_hole", base([tube("ring", rin + 30, 100, (0, 0, 0), rmin=rin), tube("core", rin + eps, 100, (0, 0, 0))])
    yield "daughter_wall", base([tube("mother", R1, 100, (0, 0, 0)), tube("d", R1 / 2, 50, (R1 / 2 + eps, 0, 0), parent="mother")])
    yield "sphere_in_hole", base([tube("ring", rin + 30, 200, (0, 0, 0), rmin=rin), sphere("ball", rin / 2, (rin / 2 + eps, 0, 0))])
    h = rng.uniform(20, 60)
    yield "cone_box", base([{"name": "cone", "shape": {"type": "cone", "rmax1": L(R1), "rmax2": L(R1), "length": L(2 * h)},
                             "material": "G4_Fe", "position": [0, 0, 0]},
                            {"name": "box", "shape": {"type": "box", "size": [L(50), L(50), L(50)]}, "material": "G4_Fe",
                             "position": [L(R1 + 25 - eps), 0, 0]}])
with out.open("w") as fh:
    k = 0
    for i in range(n):
        eps = 10 ** rng.uniform(-3, 0) * rng.choice([-1, 1])
        for cfg, spec in configs(eps):
            t0 = time.perf_counter(); rep = validate(spec); dt = time.perf_counter() - t0
            assert rep.spec is not None, (cfg, [x.message for x in rep.issues])
            codes = sorted({x.code for x in rep.issues if x.severity == "error"})
            fh.write(json.dumps({"id": f"{cfg}-{i:03d}", "base": cfg, "mutation": {"kind": cfg, "eps_mm": eps}, "spec": spec,
                                 "truth": eps > 0, "g4spec_errors": codes, "g4spec_geom": bool(GEOM & set(codes)), "validate_s": dt}) + "\n")
print("done")

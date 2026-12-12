"""Exp 1a: generate random single-volume geometry mutants and record g4spec's validation verdict.

Mutations are drawn from the failure modes listed in the g4spec README (shifts, half/full length
confusion, unit slips, rotations, pitch), not from the validator's code. Usage:
    python gen_validate.py <g4spec repo> <out.jsonl> <n_per_base> <seed>
"""
import copy, json, math, pathlib, random, sys, time

repo = pathlib.Path(sys.argv[1]); out = pathlib.Path(sys.argv[2])
n_per_base, seed = int(sys.argv[3]), int(sys.argv[4])
FINE = len(sys.argv) > 5 and sys.argv[5] == "fine"  # near-boundary perturbations
sys.path.insert(0, str(repo / "src"))
from g4spec.spec import parse_text
from g4spec.units import parse_quantity
from g4spec.validate import validate

GEOM_ERRORS = {"VOLUME_OVERLAP", "VOLUME_OUTSIDE_PARENT"}
bases = {p.stem: (p.read_text()) for p in sorted((repo / "src/g4spec/examples").glob("*.yaml"))}
bases["zoo"] = (repo / "tests/zoo.yaml").read_text()
rng = random.Random(seed)

def mm(v):
    return parse_quantity(v, "length")

def fmt(x):
    return f"{x:.6g} mm"

def mutate(spec):
    vols = spec["volumes"]
    i = rng.randrange(len(vols)); v = vols[i]; name = v["name"]
    kinds = ["shift", "resize", "rotate"] + (["pitch"] if "repeat" in v else [])
    kind = rng.choice(kinds)
    if kind == "shift":
        axis = rng.randrange(3); mag = 10 ** (rng.uniform(-3, 0) if FINE else rng.uniform(-2, 2)) * rng.choice([-1, 1])
        pos = list(v.get("position", [0, 0, 0])); pos[axis] = fmt(mm(pos[axis]) + mag); v["position"] = pos
        return {"volume": name, "kind": kind, "axis": "xyz"[axis], "delta_mm": mag}
    if kind == "resize":
        shape = v["shape"]
        keys = [k for k, val in shape.items() if k != "type" and not str(k).startswith("phi")]
        key = rng.choice(keys); r = rng.random()
        factor = (1 + rng.choice([-1, 1]) * 10 ** rng.uniform(-4, -2)) if FINE else rng.choice([0.5, 2.0]) if r < 0.3 else (rng.choice([0.1, 10.0]) if r < 0.45 else 10 ** rng.uniform(-0.3, 0.3))
        if key == "size":
            comp = rng.randrange(3); size = list(shape["size"]); size[comp] = fmt(mm(size[comp]) * factor); shape["size"] = size
            key = f"size[{comp}]"
        else:
            if mm(shape[key]) == 0: return mutate_retry(spec)
            shape[key] = fmt(mm(shape[key]) * factor)
        return {"volume": name, "kind": kind, "param": key, "factor": factor}
    if kind == "rotate":
        axis = rng.randrange(3); ang = (10 ** rng.uniform(-2, 0) if FINE else rng.uniform(0.5, 45)) * rng.choice([-1, 1])
        rot = list(v.get("rotation", [0, 0, 0]))
        cur = [parse_quantity(r, "angle") if r not in (0, "0") else 0.0 for r in rot]
        cur[axis] += math.radians(ang); v["rotation"] = [f"{c:.9g} rad" for c in cur]
        return {"volume": name, "kind": kind, "axis": "xyz"[axis], "deg": ang}
    rep = v["repeat"]; factor = 1 - 10 ** rng.uniform(-4, -1.5) if FINE else rng.uniform(0.8, 1.0)
    pitch = rep["pitch"]
    rep["pitch"] = [fmt(mm(p) * factor) for p in pitch] if isinstance(pitch, list) else fmt(mm(pitch) * factor)
    return {"volume": name, "kind": kind, "factor": factor}

def mutate_retry(spec):
    return None

with out.open("w") as fh:
    for base, text in bases.items():
        made = 0
        while made < n_per_base:
            spec = copy.deepcopy(parse_text(text))
            m = mutate(spec)
            if m is None: continue
            t0 = time.perf_counter(); rep = validate(spec); dt = time.perf_counter() - t0
            if rep.spec is None:   # schema-level failure (not expected for these mutations)
                continue
            codes = sorted({i.code for i in rep.issues if i.severity == "error"})
            fh.write(json.dumps({"id": f"{base}-{made:03d}", "base": base, "mutation": m, "spec": spec,
                                 "g4spec_errors": codes, "g4spec_geom": bool(GEOM_ERRORS & set(codes)),
                                 "validate_s": dt}) + "\n")
            made += 1
print("done")

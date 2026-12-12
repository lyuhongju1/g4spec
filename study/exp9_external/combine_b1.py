"""Combine the B1 reference pieces. Usage: combine_b1.py <refs/b1 dir> <out.json>"""
import json, math, pathlib, sys

parts = [json.loads(p.read_text()) for p in sorted(pathlib.Path(sys.argv[1]).glob("b1_*.json"))]
n = sum(p["events"] for p in parts); s = sum(p["sum_MeV"] for p in parts); s2 = sum(p["sum2"] for p in parts)
mean = s / n; var = (s2 - n * mean * mean) / (n - 1)
out = {"value": mean, "stat": math.sqrt(var / n), "events": n, "pieces": len(parts), "seeds": [p["seed"] for p in parts]}
pathlib.Path(sys.argv[2]).write_text(json.dumps(out, indent=1)); print(out)

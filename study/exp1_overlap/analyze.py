"""Exp 1c: agreement between g4spec validation and Geant4 CheckOverlaps. Usage: analyze.py mutants.jsonl g4.jsonl"""
import collections, json, sys
muts = {json.loads(l)["id"]: json.loads(l) for l in open(sys.argv[1])}
g4 = {json.loads(l)["id"]: json.loads(l) for l in open(sys.argv[2])}
tab = collections.Counter(); by_kind = collections.defaultdict(collections.Counter); by_base = collections.defaultdict(collections.Counter)
dis = []; errors = []
for i, m in muts.items():
    if i not in g4: continue
    gv = g4[i]["g4"].get("g4_overlap")
    if gv is None: errors.append(i); continue
    key = ("g4spec+" if m["g4spec_geom"] else "g4spec-") + ("/G4+" if gv else "/G4-")
    tab[key] += 1; by_kind[m["mutation"]["kind"]][key] += 1; by_base[m["base"]][key] += 1
    if m["g4spec_geom"] != gv: dis.append((i, m["mutation"], m["g4spec_errors"], g4[i]["g4"].get("bad")))
n = sum(tab.values())
print(f"n={n}  geant4 errors={len(errors)}")
for k in ("g4spec+/G4+", "g4spec-/G4-", "g4spec+/G4-", "g4spec-/G4+"): print(f"  {k}: {tab[k]}")
print(f"  agreement {(tab['g4spec+/G4+'] + tab['g4spec-/G4-']) / n:.4f}")
for name, d in (("by mutation", by_kind), ("by base", by_base)):
    print(name)
    for k, c in sorted(d.items()): print(f"  {k:24s} " + "  ".join(f"{x}:{c[x]}" for x in ("g4spec+/G4+", "g4spec-/G4-", "g4spec+/G4-", "g4spec-/G4+")))
print("disagreements:")
for d in dis: print(" ", d)

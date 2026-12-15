"""Exp 13: list the placements to adjudicate. A finding within g4spec's scope that is not reported by all four runs
(g4spec default, g4spec without limits, Geant4 at 1000 and at 10000 points) puts each of its placements on the list.
Usage: make_adjudication_lists.py  (writes adjudicate/<file>.json)"""
import json, pathlib, sys
sys.argv = [sys.argv[0], "out", "unused"]
src = pathlib.Path("compare.py").read_text(encoding="utf-8").split("summary = {}")[0]
ns = {"__name__": "lib"}; exec(src, ns)
pathlib.Path("adjudicate").mkdir(exist_ok=True)
for nl in sorted(pathlib.Path("out_nolimits").glob("g4spec_*.json")):
    s = nl.stem.removeprefix("g4spec_")
    dflt = json.loads(pathlib.Path("out", nl.name).read_text(encoding="utf-8")); cov = dflt["coverage"]
    runs = [ns["parse_g4spec"](dflt)[0], ns["parse_g4spec"](json.loads(nl.read_text(encoding="utf-8")))[0]]
    runs += [{k: d for k, d in ns["parse_g4"](pathlib.Path("out", f"g4_{r}_{s}.log")).items() if ns["in_scope"](k, cov)}
             for r in (1000, 10000)]
    allk = set().union(*runs); disputed = [k for k in allk if not all(k in r for r in runs)]
    vols = sorted({(k[1], v) for k in disputed for v in ([k[2]] if k[0] == "outside" else k[2])})
    json.dump(vols, open(f"adjudicate/{s}.json", "w"))
    print(s, "findings", len(allk), "disputed", len(disputed), "volumes", len(vols))

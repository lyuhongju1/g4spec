"""Exp 13 comparison of g4spec and Geant4 on published GDML files.

Usage: compare.py <out dir> <summary.json>

Findings are keyed per mother volume as
  ("outside", mother, A)            daughter A reaches outside its mother
  ("overlap", mother, {A, B})       siblings A and B overlap (or one encloses the other)
Geant4's findings are parsed from the GeomVol1002 text of g4_<res>_<file>.log, attributed to the placement named by the
preceding @@CHECK line. A finding counts as within g4spec's scope when every volume in it has a solid g4spec supports
and, for "outside", the mother's solid is supported too (coverage recorded by g4spec_on_gdml.py).
"""
import collections, json, pathlib, re, sys

OUT = pathlib.Path(sys.argv[1])
UNIT = {"nm": 1e-6, "um": 1e-3, "mm": 1.0, "cm": 10.0, "m": 1000.0, "km": 1e6}
PV = re.compile(r"(\S+):(-?\d+) \(([^)]+)\)")


def norm(name_copy):
    m = re.fullmatch(r"(\S+):(-?\d+)", name_copy)
    return f"{m.group(1)}#{m.group(2)}" if m else name_copy


def parse_g4(log):
    found = {}
    mother = cur = None
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    for i, line in enumerate(lines):
        if line.startswith("@@CHECK "):
            _, mother, cur = line.split(" ", 2); continue
        if "Overlap is detected for volume" not in line:
            continue
        vols = PV.findall(line)
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        dm = re.search(r"by ([-0-9.e+]+) (nm|um|mm|cm|m|km)\b", nxt)
        depth = float(dm.group(1)) * UNIT[dm.group(2)] if dm else None
        a = f"{vols[0][0]}#{vols[0][1]}" if vols else cur
        if "protrusion at mother" in nxt:
            key = ("outside", mother, a)
        elif len(vols) >= 2:
            key = ("overlap", mother, frozenset([a, f"{vols[1][0]}#{vols[1][1]}"]))
        elif "fully encapsulating" in nxt:
            b = PV.findall(nxt)
            key = ("overlap", mother, frozenset([a, f"{b[0][0]}#{b[0][1]}"])) if b else ("overlap", mother, frozenset([a]))
        else:
            continue
        found[key] = max(found.get(key) or 0.0, depth or 0.0) if depth is not None else found.get(key, 0.0)
    return found


def parse_g4spec(js):
    found, trunc = {}, []
    for it in js["issues"]:
        if it["code"] == "VOLUME_OUTSIDE_PARENT":
            found[("outside", it["mother"], it["volume"])] = it["depth_mm"]
        elif it["code"] == "VOLUME_OVERLAP":
            found[("overlap", it["mother"], frozenset(it["volumes"]))] = it["depth_mm"]
        elif "TRUNCATED" in it["code"]:
            trunc.append(it["message"])
    return found, trunc


def in_scope(key, cov):
    kind, mother, v = key
    c = cov.get(mother)
    if c is None:
        return False
    checked = set(c["checked"])
    if kind == "outside":
        return c["mother_supported"] and v in checked
    return all(x in checked for x in v)


def bins(depths):
    edges = [(0, 1e-3, "<1 um"), (1e-3, 0.1, "1-100 um"), (0.1, 1.0, "0.1-1 mm"), (1.0, 10.0, "1-10 mm"),
             (10.0, float("inf"), ">=10 mm")]
    out = collections.Counter()
    for d in depths:
        for lo, hi, lab in edges:
            if lo <= (d or 0.0) < hi:
                out[lab] += 1
    return {lab: out[lab] for _, _, lab in edges}


summary = {}
for js_path in sorted(OUT.glob("g4spec_*.json")):
    s = js_path.stem.removeprefix("g4spec_")
    js = json.loads(js_path.read_text(encoding="utf-8")); cov = js["coverage"]
    gs, trunc = parse_g4spec(js)
    dup = sum(len(c["all"]) - len(set(c["all"])) for c in cov.values())
    g4 = {r: parse_g4(OUT / f"g4_{r}_{s}.log") for r in (1000, 10000)}
    rec = {"placements": js["stats"].get("placements", 0),
           "checked_overlap": js["stats"].get("placements_checked_overlap", 0),
           "checked_containment": js["stats"].get("placements_checked_containment", 0),
           "skipped_types": js["skipped_solid_types"], "duplicate_pv_names_within_a_mother": dup,
           "g4spec_truncation_warnings": trunc, "g4spec_findings": len(gs), "g4spec_depths": bins(gs.values())}
    for r, f in g4.items():
        sc = {k: d for k, d in f.items() if in_scope(k, cov)}
        rec[f"g4_{r}_all"] = len(f); rec[f"g4_{r}_in_scope"] = len(sc); rec[f"g4_{r}_in_scope_depths"] = bins(sc.values())
        both = set(sc) & set(gs)
        rec[f"both_{r}"] = len(both)
        rec[f"g4spec_only_vs_{r}"] = sorted([[k[0], k[1], sorted(k[2]) if isinstance(k[2], frozenset) else k[2], gs[k]]
                                             for k in set(gs) - set(sc)], key=lambda x: -x[3])
        rec[f"g4_{r}_only_in_scope"] = sorted([[k[0], k[1], sorted(k[2]) if isinstance(k[2], frozenset) else k[2], sc[k]]
                                              for k in set(sc) - set(gs)], key=lambda x: -(x[3] or 0))
        rec[f"g4spec_only_vs_{r}_depths"] = bins(gs[k] for k in set(gs) - set(sc))
    rec["g4_union_in_scope"] = len({k for r in g4 for k in g4[r] if in_scope(k, cov)})
    rec["g4_out_of_scope_10000_kinds"] = dict(collections.Counter(k[0] for k in g4[10000] if not in_scope(k, cov)))
    summary[s] = rec
json.dump(summary, open(sys.argv[2], "w"), indent=1, default=list)
for s, r in summary.items():
    if r["g4spec_findings"] or r["g4_10000_all"]:
        print(f"== {s}: placements {r['placements']}, g4spec checked {r['checked_overlap']} for overlap and "
              f"{r['checked_containment']} for containment; dup names {r['duplicate_pv_names_within_a_mother']}")
        print(f"   g4spec {r['g4spec_findings']} {r['g4spec_depths']}  truncations {len(r['g4spec_truncation_warnings'])}")
        for res in (1000, 10000):
            print(f"   G4 {res}: all {r[f'g4_{res}_all']}, in scope {r[f'g4_{res}_in_scope']} {r[f'g4_{res}_in_scope_depths']}; "
                  f"both {r[f'both_{res}']}; g4spec only {len(r[f'g4spec_only_vs_{res}'])} "
                  f"{r[f'g4spec_only_vs_{res}_depths']}; G4 only (in scope) {len(r[f'g4_{res}_only_in_scope'])}")

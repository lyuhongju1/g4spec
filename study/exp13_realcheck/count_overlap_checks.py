"""Count how often agents with raw Geant4 bindings turned on Geant4's own overlap check.
Usage: count_overlap_checks.py <out.json>
Per run, from every string in transcript.json and result.json and every .py/.mac/.cc file left in work/:
  asked   - code requests the check: G4PVPlacement with True as its pSurfChk argument (8th, or 7th in the G4Transform3D form), or a last argument that
            is a name containing 'check' assigned True somewhere, or a call to .CheckOverlaps(, or /geometry/test/run
  ran     - tool output shows Geant4 ran it ('Checking overlaps for volume')
  warned  - tool output shows an overlap warning (GeomVol1002 or 'Overlap is detected')
No language model takes part."""
import collections, json, pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
SETS = [("Exp 5-6 tasks (Claude)", "exp5_agents/main"), ("Realistic tasks (Claude)", "exp5_agents/main_h"),
        ("Contradictory tasks (Claude)", "exp5_agents/main_x"), ("Open-weight, own tasks A", "exp5_agents/main_oa/partA"),
        ("Open-weight, own tasks B", "exp5_agents/main_oa/partB"), ("External keys (Claude)", "exp5_agents/main_e"),
        ("External keys (open-weight)", "exp5_agents/main_oa_e"), ("External keys, guide", "exp10_guide/main_g"),
        ("External keys, corrected guide", "exp12_template/main_t")]

def strings(o):
    if isinstance(o, str): yield o
    elif isinstance(o, dict):
        for v in o.values(): yield from strings(v)
    elif isinstance(o, list):
        for v in o: yield from strings(v)

def last_args(code):
    for m in re.finditer(r"G4PVPlacement\s*\(", code):
        i, depth, args, cur = m.end(), 1, [], ""
        while i < len(code) and depth:
            c = code[i]
            if c in "([{": depth += 1
            elif c in ")]}": depth -= 1
            if depth == 1 and c == ",": args.append(cur); cur = ""
            elif depth: cur += c
            i += 1
        args.append(cur); yield [x.strip() for x in args]

def asked(code):
    if re.search(r"\.CheckOverlaps\s*\(|/geometry/test/run", code): return True
    for args in last_args(code):
        # pSurfChk is the 8th argument of the rotation forms, and the 7th of the G4Transform3D form, where the
        # argument before the copy number is the boolean pMany
        if len(args) == 8 or (len(args) == 7 and args[4] in ("False", "True")): a = args[-1]
        else: continue
        if a == "True" or re.fullmatch(r"(pSurfChk|checkOverlaps?|check_overlaps?)\s*=\s*True", a): return True
        if re.fullmatch(r"[A-Za-z_]\w*", a) and "check" in a.lower() and re.search(rf"\b{a}\s*=\s*True\b", code):
            return True
    return False

rows = []
for label, rel in SETS:
    for f in sorted((ROOT / rel).glob("*/result.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        if not r["arm"].startswith("raw"): continue
        texts = list(strings(r))
        t = f.parent / "transcript.json"
        if t.exists(): texts += list(strings(json.loads(t.read_text(encoding="utf-8"))))
        w = f.parent / "work"
        if w.exists():
            for g in w.rglob("*"):
                if g.is_file() and g.suffix in (".py", ".mac", ".cc", ".hh") and g.stat().st_size < 2_000_000:
                    texts.append(g.read_text(encoding="utf-8", errors="replace"))
        blob = "\n".join(texts)
        rows.append({"set": label, "run": r["run_id"], "model": r["model"], "arm": r["arm"],
                     "pybind": "geant4_pybind" in blob, "asked": asked(blob),
                     "ran": "Checking overlaps for volume" in blob,
                     "warned": bool(re.search(r"GeomVol1002|Overlap is detected", blob))})
json.dump(rows, open(sys.argv[1], "w"), indent=1)
agg = collections.defaultdict(lambda: collections.Counter())
for x in rows:
    k = (x["set"], x["arm"], x["model"].split("/")[-1]); c = agg[k]; c["runs"] += 1
    for q in ("pybind", "asked", "ran", "warned"): c[q] += x[q]
print(f"{'set':32s} {'arm':11s} {'model':22s} runs pybind asked ran warned")
for k, c in agg.items():
    print(f"{k[0]:32s} {k[1]:11s} {k[2]:22s} {c['runs']:4d} {c['pybind']:6d} {c['asked']:5d} {c['ran']:3d} {c['warned']:6d}")

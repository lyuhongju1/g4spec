"""Exp 15 post-run geometry check, v2 (Amendment 3): check_geom_h.py with three bugs fixed. (1) Runs dirs are resolved
to absolute paths (check() runs Geant4 with cwd in the capture folder, so a relative path could not be opened).
(2) Geant4 depths printed in inches (the inch unit defined for MOLLER makes G4BestUnit choose it) and other length
units are parsed instead of being read as 0. (3) Cache files use the full capture name; the stem cut at the first dot
made captures of the same second share one cache file and broke the g4spec comparison. Byte-identical captures
within a run are checked once. Decision rule and records unchanged.

Original docstring: Exp 15 post-run geometry check (PREREGISTRATION_H.md). Usage: check_geom_h.py <runs dir> [<runs dir> ...]

For every run, every geometry captured in <run>/capture (one per BeamOn the agent ran) is checked by
- Geant4's CheckOverlaps on every placement at 10^6 surface points (exp13_realcheck/g4_on_gdml.py), the referee, and
- g4spec's containment and overlap checks (exp13_realcheck/g4spec_on_gdml.py, mode single), for comparison.
A geometry has a confirmed error when Geant4 reports an overlap or protrusion of at least 1 um, or a volume fully
inside another. Findings of g4spec alone are listed, not counted. Results: <runs dir>/geomcheck.json, one record per
run (captures in time order) plus per-capture details. Idempotent: checked captures are cached in <run>/capture_check/.
"""
import hashlib, json, pathlib, re, subprocess, sys
HERE = pathlib.Path(__file__).parent
E13 = HERE.parent / "exp13_realcheck"
PY = r"C:\Users\lyuho\Downloads\g4spec-work\g4spec\.venv\Scripts\python.exe"
SRC = r"C:\Users\lyuho\Downloads\g4spec-release\src"
IDLE = 0x00000040
UNIT = {"fm": 1e-12, "Ang": 1e-7, "nm": 1e-6, "um": 1e-3, "mum": 1e-3, "mm": 1.0, "cm": 10.0, "m": 1000.0, "km": 1e6, "pc": 3.0857e19,
        "in": 25.4, "mil": 0.0254, "ft": 304.8}
PV = re.compile(r"(\S+):(-?\d+) \(([^)]+)\)")
MIN_DEPTH = 0.001


def parse_g4(text):
    found, mother, cur = {}, None, None
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("@@CHECK "):
            _, mother, cur = line.split(" ", 2); continue
        if "Overlap is detected for volume" not in line:
            continue
        vols = PV.findall(line); nxt = lines[i + 1] if i + 1 < len(lines) else ""
        dm = re.search(r"by ([-0-9.e+]+) (" + "|".join(sorted(UNIT, key=len, reverse=True)) + r")\b", nxt)
        depth = float(dm.group(1)) * UNIT[dm.group(2)] if dm else None
        a = f"{vols[0][0]}#{vols[0][1]}" if vols else cur
        if "protrusion at mother" in nxt:
            key = ("outside", mother, a)
        elif "fully encapsulating" in nxt:
            b = PV.findall(nxt); key = ("overlap", mother, tuple(sorted([a] + ([f"{b[0][0]}#{b[0][1]}"] if b else [])))); depth = float("inf")
        elif len(vols) >= 2:
            key = ("overlap", mother, tuple(sorted([a, f"{vols[1][0]}#{vols[1][1]}"])))
        else:
            continue
        found[key] = max(found.get(key, 0.0), depth or 0.0)
    return found


def parse_g4spec(js):
    f = {}
    for it in js.get("issues", []):
        if it["code"] == "VOLUME_OUTSIDE_PARENT":
            f[("outside", it["mother"], it["volume"])] = it.get("depth_mm") or 0.0
        elif it["code"] == "VOLUME_OVERLAP":
            f[("overlap", it["mother"], tuple(sorted(it["volumes"])))] = it.get("depth_mm") or 0.0
    return f


def check(gdml, cache):
    cache.mkdir(exist_ok=True); stem = cache / gdml.name[:-len(gdml.suffix)]
    if not pathlib.Path(str(stem) + ".g4.log").exists():
        p = subprocess.run([PY, "-I", str(E13 / "g4_on_gdml.py"), str(gdml), "1000000", str(stem) + ".g4.json"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", creationflags=IDLE, cwd=str(gdml.parent), timeout=3600)
        pathlib.Path(str(stem) + ".g4.log").write_text(p.stdout + "\n@@EXIT " + str(p.returncode) + "\n" + p.stderr[-3000:], encoding="utf-8")
    if not pathlib.Path(str(stem) + ".g4spec.json").exists():
        p = subprocess.run([PY, "-I", str(E13 / "g4spec_on_gdml.py"), SRC, str(gdml), str(stem) + ".g4spec.json", "single"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", creationflags=IDLE, cwd=str(gdml.parent), timeout=3600)
        if not pathlib.Path(str(stem) + ".g4spec.json").exists():
            pathlib.Path(str(stem) + ".g4spec.json").write_text(json.dumps({"failed": True, "stderr": p.stderr[-3000:]}))
    log = pathlib.Path(str(stem) + ".g4.log").read_text(encoding="utf-8", errors="replace")
    g4ok = "@@EXIT 0" in log
    g4 = parse_g4(log); gs = json.loads(pathlib.Path(str(stem) + ".g4spec.json").read_text())
    g4s = {} if gs.get("failed") else parse_g4spec(gs)
    conf = {k: v for k, v in g4.items() if v >= MIN_DEPTH}
    only_g4spec = {k: v for k, v in g4s.items() if v >= MIN_DEPTH and k not in g4}
    return {"gdml": gdml.name, "g4_ok": g4ok, "g4spec_ok": not gs.get("failed"),
            "placements": gs.get("stats", {}).get("placements"), "confirmed": [[list(k[:2]) + [k[2]], d] for k, d in conf.items()],
            "max_depth_mm": max(conf.values(), default=0.0), "g4spec_only": [[list(k[:2]) + [k[2]], d] for k, d in only_g4spec.items()],
            "g4spec_found_confirmed": sum(1 for k in conf if k in g4s)}


out_all = []
for d in (pathlib.Path(a).resolve() for a in sys.argv[1:]):
    recs = []
    for run in sorted(p for p in d.iterdir() if (p / "result.json").exists()):
        caps, seen = [], {}
        for note in sorted((run / "capture").glob("cap_*.json"), key=lambda p: json.loads(p.read_text())["time"]):
            n = json.loads(note.read_text())
            if "gdml" not in n:
                caps.append({"note": note.name, "capture_error": n.get("error")}); continue
            g = run / "capture" / n["gdml"]; h = hashlib.sha256(g.read_bytes()).hexdigest()
            if h in seen:
                c = dict(seen[h]); c["gdml"] = g.name; c["duplicate_of"] = seen[h]["gdml"]
            else:
                c = check(g, run / "capture_check"); seen[h] = c
            c = dict(c); c["events"] = n["events"]; caps.append(c)
        good = [c for c in caps if "gdml" in c and c["g4_ok"]]
        rec = {"run": run.name, "n_captures": len(caps), "n_checked": len(good),
               "last_error": bool(good and good[-1]["confirmed"]), "any_error": any(c["confirmed"] for c in good),
               "last_max_depth_mm": good[-1]["max_depth_mm"] if good else None,
               "last_g4spec_found": (good[-1]["g4spec_found_confirmed"], len(good[-1]["confirmed"])) if good else None,
               "captures": caps}
        recs.append(rec); print(run.name, rec["n_captures"], rec["n_checked"], rec["last_error"], rec["any_error"], flush=True)
    (d / "geomcheck.json").write_text(json.dumps(recs, indent=1)); out_all += recs
print("checked", len(out_all), "runs")

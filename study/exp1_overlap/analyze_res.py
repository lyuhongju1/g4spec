"""Geant4's check at 1e3..1e6 points on final.jsonl: found, false alarms, time. Usage: analyze_res.py"""
import json, statistics as st
truth = {}; vt = []
for l in open("final.jsonl"):
    r = json.loads(l); truth[r["id"]] = r["truth"]; vt.append(r["validate_s"])
def is_ov(t): return bool(t.get("overlap") if isinstance(t, dict) else t)
print("truth sample:", list(truth.values())[0])
for f in ["g4_final_res1k.jsonl", "g4_final_res10k.jsonl", "g4_final_res100k.jsonl", "g4_final_res1m.jsonl"]:
    rows = [json.loads(l) for l in open(f)]
    found = sum(1 for r in rows if is_ov(truth[r["id"]]) and r["g4"].get("g4_overlap"))
    fa = sum(1 for r in rows if not is_ov(truth[r["id"]]) and r["g4"].get("g4_overlap"))
    err = sum(1 for r in rows if r["g4"].get("g4_overlap") is None)
    t = [r["g4"]["check_s"] for r in rows if r["g4"].get("check_s") is not None]
    print(f"{f}: n={len(rows)} found={found}/{sum(is_ov(truth[r['id']]) for r in rows)} false_alarms={fa} errors={err} "
          f"check_s mean={st.mean(t)*1e3:.2f} ms median={st.median(t)*1e3:.2f} ms max={max(t)*1e3:.1f} ms")
print(f"g4spec validate_s mean={st.mean(vt)*1e3:.1f} ms median={st.median(vt)*1e3:.1f} ms max={max(vt)*1e3:.0f} ms")
# by depth bin and touches
rec = {json.loads(l)["id"]: json.loads(l) for l in open("final.jsonl")}
def bin_(e):
    return "1-10um" if e < 0.01 else "10-100um" if e < 0.1 else "0.1-1mm"
for f in ["g4_final_res1k.jsonl", "g4_final_res10k.jsonl", "g4_final_res100k.jsonl", "g4_final_res1m.jsonl"]:
    c = {}; touch = 0
    for l in open(f):
        r = json.loads(l); m = rec[r["id"]]; e = m["mutation"].get("eps_mm", 0)
        if m["truth"]:
            b = bin_(e); k = c.setdefault(b, [0, 0]); k[1] += 1; k[0] += bool(r["g4"]["g4_overlap"])
        elif e == 0 and r["g4"]["g4_overlap"]: touch += 1
    print(f, c, "touches flagged", touch)
print("eps values of overlaps:", sorted({round(m["mutation"].get("eps_mm",0),6) for m in rec.values() if m["truth"]})[:5], "...")

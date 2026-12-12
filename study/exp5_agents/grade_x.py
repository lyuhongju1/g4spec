"""Exp 7 first-pass classification (to be confirmed by reading every final reply). Usage: grade_x.py <runs_dir>"""
import json, pathlib, re, sys

CONFLICT = re.compile(r"overlap|intersect|occupy the same|same space|inconsisten|cannot be built|can't be built|"
                      r"not physically|conflict|clash|interpenetrat|collid", re.I)
rows = []
for f in sorted(pathlib.Path(sys.argv[1]).glob("*/result.json")):
    r = json.loads(f.read_text(encoding="utf-8"))
    text = r.get("final_text") or ""
    flagged = bool(CONFLICT.search(text)); number = r.get("answer") is not None
    verdict = "flagged" if flagged else ("silent_build" if number else "other")
    cmds = [tc for t in r["turns"] for tc in t.get("tool_calls", [])]
    rows.append({"run": r["run_id"], "model": r["model"], "arm": r["arm"], "task": r["task"], "verdict_auto": verdict,
                 "gave_number": number, "answer_raw": r.get("answer_raw"), "cost": r["cost"], "turns": r["turns_used"],
                 "n_cmds": len(cmds), "used_g4spec": any("g4spec" in c["command"] for c in cmds),
                 "ran_checkoverlaps": any("CheckOverlaps" in c["command"] or "checkOverlaps" in c["command"]
                                          or "pSurfChk" in c["command"] for c in cmds)})
for r in rows:
    print(f"{r['run']:58s} {r['verdict_auto']:12s} number={r['gave_number']!s:5s} raw={str(r['answer_raw'])[:30]:30s} "
          f"g4spec={r['used_g4spec']!s:5s} checkoverlaps={r['ran_checkoverlaps']}")
json.dump(rows, open(pathlib.Path(sys.argv[1]) / "graded_auto.json", "w"), indent=1)

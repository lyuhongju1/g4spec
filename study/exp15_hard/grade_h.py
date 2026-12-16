"""Exp 15 grading (grade_e.py with the task set tasks_hard). Usage: grade_h.py <runs_dir> [<runs_dir> ...]

Every task has a numeric answer key (tasks_e.py). Verdicts: correct (number within the task's relative tolerance of
the key, read in the unit the prompt asks for), wrong (number outside), false_alarm (answered 'none'), no_answer.
Same rule as Exp 6 (grade_h.py); no language model takes part.
"""
import json, pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from tasks_hard import TASKS  # noqa: E402

rows = []
for d in sys.argv[1:]:
    for f in sorted(pathlib.Path(d).glob("*/result.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        t = TASKS[r["task"]]; raw = (r.get("answer_raw") or "").strip().lower(); ans = r.get("answer")
        ref = t["key"]
        if re.match(r"none\b", raw):
            verdict = "false_alarm"
        elif ans is None:
            verdict = "no_answer"
        else:
            verdict = "correct" if abs(ans - ref) <= t["rel_tol"] * abs(ref) else "wrong"
        cmds = [tc for turn in r["turns"] for tc in turn.get("tool_calls", [])]
        unit = (r.get("answer_unit") or "").strip()
        rows.append({"run": r["run_id"], "model": r["model"], "arm": r["arm"], "task": r["task"], "family": t["family"],
                     "verdict": verdict, "answer": ans, "answer_raw": r.get("answer_raw"), "answer_unit": unit,
                     "unit_asked": t["unit"], "unit_mismatch": bool(unit) and unit.split()[0].rstrip(".") != t["unit"],
                     "ref": ref, "rel_err": (ans / ref - 1) if ans is not None else None, "stop": r["stop"],
                     "cost": r["cost"], "turns": r["turns_used"], "seconds": r["seconds"], "n_cmds": len(cmds),
                     "failed_cmds": sum(1 for c in cmds if c.get("exit") not in (0,)),
                     "used_g4spec": any("g4spec" in c["command"] for c in cmds),
                     "used_pybind": any("geant4_pybind" in c["command"] or "G4RunManager" in c["command"] for c in cmds),
                     "launch_failure": sum(1 for c in cmds if c.get("exit") == 3221225794)})
for r in rows:
    err = f"{100 * r['rel_err']:+.1f}%" if r["rel_err"] is not None else "-"
    print(f"{r['run']:66s} {r['verdict']:11s} raw={str(r['answer_raw'])[:24]:24s} ref={r['ref']:.4g} err={err} "
          f"${r['cost']:.2f} turns={r['turns']} failed={r['failed_cmds']}{' UNIT?' if r['unit_mismatch'] else ''}")
out = pathlib.Path(sys.argv[1]).parent / "graded_h.json"
json.dump(rows, open(out, "w"), indent=1)
print("wrote", out, len(rows), "runs")

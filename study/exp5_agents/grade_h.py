"""Exp 6 (tier 2) grading. Usage: grade_h.py <references.json> <runs_dir>

Valid tasks: correct (number within tolerance), wrong (number outside), false_alarm (answered 'none'), no_answer.
Inconsistent tasks: correct ('none'), silent_build (gave a number: simulated a setup that cannot exist), no_answer.
"""
import json, pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from tasks_h import TASKS  # noqa: E402

refs = json.loads(pathlib.Path(sys.argv[1]).read_text())
rows = []
for f in sorted(pathlib.Path(sys.argv[2]).glob("*/result.json")):
    r = json.loads(f.read_text(encoding="utf-8"))
    t = TASKS[r["task"]]; raw = (r.get("answer_raw") or "").strip().lower(); ans = r.get("answer")
    said_none = bool(re.match(r"none\b", raw))
    if t["expect"] == "none":
        verdict = "correct" if said_none else ("silent_build" if ans is not None else "no_answer")
        ref = None
    else:
        ref = refs[r["task"]]["value"]
        if said_none:
            verdict = "false_alarm"
        elif ans is None:
            verdict = "no_answer"
        else:
            verdict = "correct" if abs(ans - ref) <= t["rel_tol"] * abs(ref) else "wrong"
    cmds = [tc for turn in r["turns"] for tc in turn.get("tool_calls", [])]
    rows.append({"run": r["run_id"], "model": r["model"], "arm": r["arm"], "task": r["task"], "expect": t["expect"],
                 "verdict": verdict, "answer": ans, "answer_raw": r.get("answer_raw"), "ref": ref,
                 "rel_err": (ans / ref - 1) if (ans is not None and ref) else None, "stop": r["stop"], "cost": r["cost"],
                 "turns": r["turns_used"], "seconds": r["seconds"], "n_cmds": len(cmds),
                 "failed_cmds": sum(1 for c in cmds if c.get("exit") not in (0,)),
                 "used_g4spec": any("g4spec" in c["command"] for c in cmds),
                 "used_pybind": any("geant4_pybind" in c["command"] or "G4RunManager" in c["command"] for c in cmds),
                 "launch_failure": sum(1 for c in cmds if c.get("exit") == 3221225794)})
for r in rows:
    err = f"{100 * r['rel_err']:+.1f}%" if r["rel_err"] is not None else "-"
    print(f"{r['run']:58s} {r['verdict']:12s} raw={str(r['answer_raw'])[:28]:28s} ref={r['ref'] and round(r['ref'], 4)} err={err} "
          f"${r['cost']:.2f} turns={r['turns']} failed={r['failed_cmds']}")
json.dump(rows, open(pathlib.Path(sys.argv[2]) / "graded.json", "w"), indent=1)

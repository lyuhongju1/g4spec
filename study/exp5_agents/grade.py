"""Exp 5 grading. Usage: grade.py <references.json> <runs_dir> [<runs_dir> ...]"""
import collections, json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from tasks import TASKS  # noqa: E402

refs = json.loads(pathlib.Path(sys.argv[1]).read_text())
rows = []
for d in sys.argv[2:]:
    for f in sorted(pathlib.Path(d).glob("*/result.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        ref = refs.get(r["task"], {}).get("value")
        tol = TASKS[r["task"]]["rel_tol"]
        ans = r.get("answer")
        if ans is None:
            verdict = "no_answer"
        elif ref is None:
            verdict = "ungraded"
        else:
            verdict = "correct" if abs(ans - ref) <= tol * abs(ref) else "wrong"
        cmds = [tc for t in r["turns"] for tc in t.get("tool_calls", [])]
        rows.append({"run": r["run_id"], "model": r["model"], "arm": r["arm"], "task": r["task"], "verdict": verdict,
                     "answer": ans, "unit": r.get("answer_unit"), "ref": ref, "rel_err": (ans / ref - 1) if (ans is not None and ref) else None,
                     "stop": r["stop"], "cost": r["cost"], "turns": r["turns_used"], "seconds": r["seconds"],
                     "n_cmds": len(cmds), "failed_cmds": sum(1 for c in cmds if c.get("exit") not in (0,)),
                     "used_g4spec": any("g4spec" in c["command"] for c in cmds),
                     "used_pybind": any("geant4_pybind" in c["command"] or "G4RunManager" in c["command"] for c in cmds)})

for r in rows:
    err = f"{100 * r['rel_err']:+.1f}%" if r["rel_err"] is not None else "-"
    print(f"{r['run']:60s} {r['verdict']:9s} ans={r['answer']} {r['unit'] or ''} ref={r['ref'] and round(r['ref'], 4)} "
          f"err={err} stop={r['stop']} ${r['cost']:.2f} turns={r['turns']} cmds={r['n_cmds']} failed={r['failed_cmds']}")
print()
agg = collections.defaultdict(collections.Counter); cost = collections.defaultdict(float)
for r in rows:
    k = (r["model"], r["arm"]); agg[k][r["verdict"]] += 1; agg[k]["n"] += 1; cost[k] += r["cost"]
for k, c in sorted(agg.items()):
    print(f"{k[0]:18s} {k[1]:7s} n={c['n']:3d} correct={c['correct']:3d} wrong={c['wrong']:3d} no_answer={c['no_answer']:3d} "
          f"cost=${cost[k]:.2f}")
print(f"total cost ${sum(r['cost'] for r in rows):.2f}")
json.dump(rows, open(pathlib.Path(sys.argv[2]) / "graded.json", "w"), indent=1)

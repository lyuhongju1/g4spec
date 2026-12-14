"""Exp 11 post-processing, started at launch so that no manual step is needed. Waits for the runner's final log line,
then runs the frozen scripts in order: grade_e.py, revalidate_n.py (g4spec environment, checks on) and analyze_n.py.
Outputs go to grade_n_out.txt, revalidated_n.json, analyze_n_out.txt; progress to postprocess_n.log."""
import pathlib, subprocess, time
HERE = pathlib.Path(__file__).parent; ROOT = HERE.parent
ANA = str(ROOT / ".venv-ana" / "Scripts" / "python.exe")
G4 = r"C:\Users\lyuho\Downloads\g4spec-work\g4spec\.venv\Scripts\python.exe"
LOG = HERE / "main_n" / "run_all_oa_n.log"; plog = open(HERE / "postprocess_n.log", "a", buffering=1, encoding="utf-8")
while not (LOG.exists() and any(l.startswith("stopped:") for l in LOG.read_text(encoding="utf-8", errors="replace").splitlines())):
    time.sleep(120)
plog.write(time.strftime("%Y-%m-%d %H:%M ") + "runner finished, post-processing\n")
steps = [([ANA, "-I", "-X", "utf8", str(ROOT / "exp5_agents" / "grade_e.py"), str(HERE / "main_n")], "grade_n_out.txt"),
         ([G4, "-I", str(HERE / "revalidate_n.py"), str(HERE / "main_n")], "revalidate_n_out.txt"),
         ([ANA, "-I", "-X", "utf8", str(HERE / "analyze_n.py")], "analyze_n_out.txt")]
for cmd, out in steps:
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT,
                       creationflags=0x00000040)
    (HERE / out).write_text(p.stdout + ("\n--- stderr\n" + p.stderr if p.returncode else ""), encoding="utf-8")
    plog.write(time.strftime("%Y-%m-%d %H:%M ") + f"{out} exit={p.returncode}\n")
plog.write(time.strftime("%Y-%m-%d %H:%M ") + "done\n")

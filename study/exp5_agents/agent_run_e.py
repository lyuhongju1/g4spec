"""Exp 9 copy of agent_run.py: task set tasks_e only, and g4spec 0.1.1 (one bug fix, see PREREGISTRATION_E.md).

Exp 5 harness: one agent attempts one task in one arm, with a bash tool on this machine.

Arms
  raw     Python environment with geant4-pybind (Geant4 11.4.1, datasets installed), no g4spec.
  g4spec  g4spec's environment (g4spec + geant4-pybind) and g4spec's agent skill file in the prompt.

Manual agent loop on the Messages API (no beta dependency) so every turn's usage is metered
against a hard cost cap and the full transcript is kept. The API key is removed from the
environment of every command the agent runs.

Usage: agent_run.py --task T --arm raw|g4spec --model M --rep N --out DIR [--max-cost USD] [--max-turns N]
"""
import argparse, json, os, pathlib, re, subprocess, sys, time

import anthropic

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import importlib  # noqa: E402

BASH = r"C:\Program Files\Git\bin\bash.exe"
PAPER = pathlib.Path(r"C:\Users\lyuho\Downloads\g4spec-paper")
VENVS = {"raw": PAPER / ".venv-raw" / "Scripts",
         "g4spec": pathlib.Path(r"C:\Users\lyuho\Downloads\g4spec-work\g4spec\.venv\Scripts")}
SKILL = pathlib.Path(r"C:\Users\lyuho\Downloads\g4spec-work\g4spec\skills\g4spec\SKILL.md")
# $ per million tokens: input, output, cache write (5 min), cache read
PRICES = {"claude-opus-5-5": (4.00, 20.00, 5.00, 0.20), "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
          "claude-sonnet-5-5": (2.00, 10.00, 2.50, 0.10)}
CMD_TIMEOUT_S = 1200
RUN_WALL_S = 3600
MAX_TOOL_CHARS = 12000

BASE_SYSTEM = """You are an experienced experimental physicist. You work on a Windows 11 machine through a bash tool (Git Bash).
Each bash command runs in a fresh shell that starts in your working directory; `cd` and shell variables do not persist between commands, but files do.
`python` is Python 3.12 in a prepared environment. Install nothing and do not download anything.
Long simulations are fine, but a single command is stopped after 20 minutes, so keep each run below that.
Work out the answer by simulation, check that your setup matches the question, and then answer."""

ARM_SYSTEM = {
    "raw": """The Python environment has geant4_pybind 0.1.3 (Python bindings for Geant4 11.4.1) with all Geant4 physics datasets installed, plus numpy, scipy, pandas, pyarrow and matplotlib.""",
    "g4spec": """The Python environment has g4spec 0.1.1, an agent-oriented front end to Geant4 (the `g4spec` command), with all Geant4 physics datasets installed, plus geant4_pybind 0.1.3 (Geant4 11.4.1), numpy, pandas and pyarrow.
g4spec's documentation for agents follows.

""" + SKILL.read_text(encoding="utf-8").split("---", 2)[-1].strip(),
}


def agent_env(arm: str, work: pathlib.Path) -> dict:
    # Exp 9: strip every credential-like variable (Exp 5-7 stripped only ANTHROPIC*; Exp 8 also OPENROUTER* and *API_KEY*)
    env = {k: v for k, v in os.environ.items()
           if not any(s in k.upper() for s in ("ANTHROPIC", "OPENROUTER", "API_KEY", "TOKEN", "SECRET", "PASSWORD"))}
    env["PATH"] = os.pathsep.join([str(VENVS[arm]), r"C:\Program Files\Git\usr\bin", r"C:\Program Files\Git\bin",
                                   env.get("PATH", "")])
    env["VIRTUAL_ENV"] = str(VENVS[arm].parent)
    env["PYTHONUTF8"] = "1"
    env["G4SPEC_RUNS_DIR"] = str(work / "g4spec_runs")
    env["HOME"] = str(work)  # keep `~` inside the run directory; Python finds the datasets via USERPROFILE
    env.pop("PYTHONPATH", None)
    return env


import ctypes  # noqa: E402

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateJobObjectW.restype = ctypes.c_void_p
_k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
_k32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_k32.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
_k32.CloseHandle.argtypes = [ctypes.c_void_p]


def run_bash(command: str, work: pathlib.Path, env: dict) -> tuple[str, dict]:
    """run_bash with the registered 20-min limit enforced on the whole process tree (added 2026-12-10 19:55).
    On Windows, subprocess.run's timeout kills only the outer bash; a surviving inner bash (seen with `find /`) kept the
    pipes open and the run hung for hours. Same output and metadata format as run_bash."""
    t0 = time.time()
    p = subprocess.Popen([BASH, "-c", command], cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         stdin=subprocess.DEVNULL)
    job = _k32.CreateJobObjectW(None, None)  # every descendant inherits the job, including MSYS-forked ones
    if job:
        _k32.AssignProcessToJobObject(job, int(p._handle))
    try:
        so, se = p.communicate(timeout=CMD_TIMEOUT_S)
        out = (so + se).decode("utf-8", errors="replace"); meta = {"exit": p.returncode, "seconds": round(time.time() - t0, 1)}
    except subprocess.TimeoutExpired:
        if job:
            _k32.TerminateJobObject(job, 1)
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        try:
            so, se = p.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            so, se = b"", b""
        out = (so + se).decode("utf-8", errors="replace") + f"\n[command stopped after {CMD_TIMEOUT_S} s]"
        meta = {"exit": None, "timeout": True, "seconds": CMD_TIMEOUT_S}
    if job:
        _k32.CloseHandle(job)
    if len(out) > MAX_TOOL_CHARS:
        half = MAX_TOOL_CHARS // 2
        out = out[:half] + f"\n[... {len(out) - MAX_TOOL_CHARS} characters omitted ...]\n" + out[-half:]
    if meta.get("exit") not in (0, None):
        out += f"\n[exit status {meta['exit']}]"
    return out or "[no output]", meta



def cost(model: str, u) -> float:
    pin, pout, pw, pr = PRICES[model]
    return (u.input_tokens * pin + u.output_tokens * pout + (u.cache_creation_input_tokens or 0) * pw
            + (u.cache_read_input_tokens or 0) * pr) / 1e6


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True); ap.add_argument("--arm", required=True, choices=["raw", "g4spec"])
    ap.add_argument("--model", required=True); ap.add_argument("--rep", type=int, required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--max-cost", type=float, default=5.0)
    ap.add_argument("--max-turns", type=int, default=50); ap.add_argument("--effort", default="high")
    ap.add_argument("--taskset", default="tasks_e", choices=["tasks_e"])
    a = ap.parse_args()
    ts = importlib.import_module(a.taskset); COMMON_RULES, TASKS = ts.COMMON_RULES, ts.TASKS

    run_id = f"{a.model}__{a.arm}__{a.task}__r{a.rep}"
    root = pathlib.Path(a.out) / run_id
    if (root / "result.json").exists():
        print("exists", run_id); return 0
    work = root / "work"; work.mkdir(parents=True, exist_ok=True)
    env = agent_env(a.arm, work)
    system = BASE_SYSTEM + "\n\n" + ARM_SYSTEM[a.arm]
    user = TASKS[a.task]["prompt"] + "\n\n" + COMMON_RULES
    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": user}]
    log = {"run_id": run_id, "task": a.task, "arm": a.arm, "model": a.model, "rep": a.rep, "effort": a.effort,
           "system": system, "user": user, "turns": [], "started": time.time()}
    total, stop, final_text = 0.0, None, ""
    t_start = time.time()
    for turn in range(a.max_turns):
        if total >= a.max_cost: stop = "cost_cap"; break
        if time.time() - t_start > RUN_WALL_S: stop = "wall_clock"; break
        try:
            resp = client.messages.create(model=a.model, max_tokens=16000, system=system,
                                          tools=[{"type": "bash_20250124", "name": "bash"}], messages=messages,
                                          output_config={"effort": a.effort}, cache_control={"type": "ephemeral"})
        except anthropic.APIStatusError as exc:
            stop = f"api_error_{exc.status_code}"; log["error"] = str(exc)[:2000]; break
        except anthropic.APIConnectionError as exc:
            stop = "api_connection_error"; log["error"] = str(exc)[:2000]; break
        c = cost(a.model, resp.usage); total += c
        texts = [b.text for b in resp.content if b.type == "text"]
        tools = [b for b in resp.content if b.type == "tool_use"]
        entry = {"turn": turn, "stop_reason": resp.stop_reason, "cost": c, "usage": resp.usage.model_dump(),
                 "text": texts, "tool_calls": []}
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason == "refusal":
            stop = "refusal"; entry["stop_details"] = resp.stop_details.model_dump() if resp.stop_details else None
            log["turns"].append(entry); break
        if resp.stop_reason == "pause_turn":
            log["turns"].append(entry); continue
        if resp.stop_reason == "max_tokens" and not tools:
            messages.append({"role": "user", "content": "Your reply was cut off. Continue."})
            log["turns"].append(entry); continue
        if not tools:
            final_text = "\n".join(texts); stop = "end_turn"; log["turns"].append(entry); break
        results = []
        for b in tools:
            if b.input.get("restart"):
                out, meta = "Shell restarted (each command already runs in a fresh shell).", {"exit": 0}
            else:
                cmd = str(b.input.get("command", ""))
                out, meta = run_bash(cmd, work, env)
                entry["tool_calls"].append({"command": cmd, **meta, "output_head": out[:3000]})
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
        messages.append({"role": "user", "content": results})
        log["turns"].append(entry)
        print(f"[{run_id}] turn {turn} ${total:.3f} {[tc['command'][:80] for tc in entry['tool_calls']]}", flush=True)
    else:
        stop = "max_turns"

    m = re.findall(r"FINAL ANSWER:\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*([^\n]*)", final_text)
    raw = re.findall(r"FINAL ANSWER:\s*([^\n]*)", final_text)
    log["answer_raw"] = raw[-1].strip() if raw else None
    log["taskset"] = a.taskset
    log.update(stop=stop, final_text=final_text, answer=float(m[-1][0]) if m else None,
               answer_unit=m[-1][1].strip() if m else None, cost=total, turns_used=len(log["turns"]),
               seconds=round(time.time() - t_start, 1))
    (root / "transcript.json").write_text(json.dumps(
        [{"role": x["role"], "content": x["content"] if isinstance(x["content"], str) else
          [blk if isinstance(blk, dict) else blk.model_dump() for blk in x["content"]]} for x in messages],
        indent=1, default=str), encoding="utf-8")
    (root / "result.json").write_text(json.dumps(log, indent=1, default=str), encoding="utf-8")
    print(f"[{run_id}] done stop={stop} answer={log['answer']} {log['answer_unit']} cost=${total:.3f} "
          f"turns={log['turns_used']} {log['seconds']} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

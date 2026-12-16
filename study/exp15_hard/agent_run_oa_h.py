"""Exp 15 harness (PREREGISTRATION_H.md): exp12_template/agent_run_oa_t.py with four arms on the harder task set tasks_hard.
Arms: raw, raw_guide2 (the Exp 12 guide, read from exp12_template/guide_pybind_v2.md), g4spec, g4spec_nocheck (the Exp 11
switch). In every arm PYTHONPATH carries a sitecustomize that records the geometry of each simulation the agent runs
(capture_site/; nocheck_capture_site/ adds the Exp 11 switch), written to <run>/capture outside the working folder.
Everything else is identical to agent_run_oa_t.py; diff the two files to check.
"""
"""Exp 12 harness: exp10_guide/agent_run_oa_g.py with the guide replaced by guide_pybind_v2.md (corrected depth scoring) and the arm named raw_guide2.
Exp 10 harness: agent_run_oa_e.py (Exp 9, open-weight) with one added arm, raw_guide = the raw arm (geant4_pybind
only, same environment) plus a short usage guide for geant4_pybind in the system prompt (guide_pybind.md, frozen by
hash in PREREGISTRATION_G.sha256). Everything else is identical to agent_run_oa_e.py; diff the two files to check.
"""
"""Exp 9 copy of the Exp 8 harness (imports agent_run_e: task set tasks_e, g4spec 0.1.1; the tree-kill runner is
now in agent_run_e itself).

Exp 8 harness: the same agent task with an open-weight model through OpenRouter (OpenAI-compatible API).

Everything that is not the API layer is imported from agent_run.py so the two harnesses cannot drift:
system prompts, arms, environment stripping (no API keys reach the agent), the bash runner, limits and output
format. The bash tool is a function tool with the same behaviour as Anthropic's bash tool in Exp 5-7.

Usage: agent_run_oa.py --task T --arm raw|g4spec --model qwen/qwen3.6-27b --provider DeepInfra --rep N --out DIR
       [--taskset tasks] [--max-cost USD] [--max-turns N]
"""
import argparse, importlib, json, os, pathlib, re, sys, time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout

from openai import OpenAI, APIError, APIConnectionError, RateLimitError

REQUEST_HARD_S = 900   # added 2026-12-10 19:50 after two runs hung >2 h in their first request (OpenRouter keep-alive
                       # bytes defeat the client's read timeout). A request past this is an infrastructure failure.
MIN_GAP_S = 6.5        # at most one request per 6.5 s per worker (new-account limit: 20 requests/min/model)
RATE_RETRIES = 40      # 429 responses are retried with backoff and do not count as agent turns

sys.path.insert(0, str(pathlib.Path(__file__).parent))
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "exp5_agents"))
import agent_run_e as base  # noqa: E402  (prompts, arms, env, bash runner, limits)
sys.path.insert(0, str(pathlib.Path(__file__).parent))  # Amendment 1: this folder first, so tasks_hard cannot be shadowed
import ctypes, subprocess  # noqa: E402

GUIDE = (pathlib.Path(__file__).parent.parent / "exp12_template" / "guide_pybind_v2.md").read_text(encoding="utf-8")
base.ARM_SYSTEM["raw_guide2"] = base.ARM_SYSTEM["raw"] + "\nA usage guide for geant4_pybind follows.\n\n" + GUIDE.strip()
base.VENVS["raw_guide2"] = base.VENVS["raw"]
base.ARM_SYSTEM["g4spec_nocheck"] = base.ARM_SYSTEM["g4spec"]
base.VENVS["g4spec_nocheck"] = base.VENVS["g4spec"]
SITE = {a: pathlib.Path(__file__).parent / ("nocheck_capture_site" if a == "g4spec_nocheck" else "capture_site")
        for a in ("raw", "raw_guide2", "g4spec", "g4spec_nocheck")}
_agent_env = base.agent_env


def _agent_env_h(arm, work):
    env = _agent_env("g4spec" if arm == "g4spec_nocheck" else arm, work)
    env["PYTHONPATH"] = str(SITE[arm])
    env["G4_GEOM_CAPTURE"] = str(work.parent / "capture")
    return env


base.agent_env = _agent_env_h

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateJobObjectW.restype = ctypes.c_void_p
_k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
_k32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_k32.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
_k32.CloseHandle.argtypes = [ctypes.c_void_p]


def _run_bash_tree(command, work, env):
    """base.run_bash with the registered 20-min limit enforced on the whole process tree (added 2026-12-10 19:55).
    On Windows, subprocess.run's timeout kills only the outer bash; a surviving inner bash (seen with `find /`) kept the
    pipes open and the run hung for hours. Same output and metadata format as base.run_bash."""
    t0 = time.time()
    try:
        p = subprocess.Popen([base.BASH, "-c", command], cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             stdin=subprocess.DEVNULL)
    except OSError as exc:  # Deviation 1 (2026-12-11 21:33): e.g. WinError 206, command longer than Windows allows; was a harness crash
        return (f"bash: command could not be started: {exc.strerror or exc} ({len(command)} characters)",
                {"exit": None, "launch_error": True, "seconds": round(time.time() - t0, 1)})
    job = _k32.CreateJobObjectW(None, None)  # every descendant inherits the job, including MSYS-forked ones
    if job:
        _k32.AssignProcessToJobObject(job, int(p._handle))
    try:
        so, se = p.communicate(timeout=base.CMD_TIMEOUT_S)
        out = (so + se).decode("utf-8", errors="replace"); meta = {"exit": p.returncode, "seconds": round(time.time() - t0, 1)}
    except subprocess.TimeoutExpired:
        if job:
            _k32.TerminateJobObject(job, 1)
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        try:
            so, se = p.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            so, se = b"", b""
        out = (so + se).decode("utf-8", errors="replace") + f"\n[command stopped after {base.CMD_TIMEOUT_S} s]"
        meta = {"exit": None, "timeout": True, "seconds": base.CMD_TIMEOUT_S}
    if job:
        _k32.CloseHandle(job)
    if len(out) > base.MAX_TOOL_CHARS:
        half = base.MAX_TOOL_CHARS // 2
        out = out[:half] + f"\n[... {len(out) - base.MAX_TOOL_CHARS} characters omitted ...]\n" + out[-half:]
    if meta.get("exit") not in (0, None):
        out += f"\n[exit status {meta['exit']}]"
    return out or "[no output]", meta


base.run_bash = _run_bash_tree

BASH_TOOL = {"type": "function", "function": {
    "name": "bash",
    "description": ("Run a bash command (Git Bash on Windows) and return its combined stdout and stderr. Each call starts a "
                    "fresh shell in your working directory; files persist between calls, cd and variables do not."),
    "parameters": {"type": "object", "properties": {"command": {"type": "string", "description": "The command to run."}},
                   "required": ["command"], "additionalProperties": False}}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True); ap.add_argument("--arm", required=True, choices=["raw", "raw_guide2", "g4spec", "g4spec_nocheck"])
    ap.add_argument("--model", required=True); ap.add_argument("--provider", required=True)
    ap.add_argument("--rep", type=int, required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--taskset", default="tasks_hard", choices=["tasks_hard"])
    ap.add_argument("--max-cost", type=float, default=2.0); ap.add_argument("--max-turns", type=int, default=50)
    a = ap.parse_args()
    ts = importlib.import_module(a.taskset)

    run_id = f"{a.model.replace('/', '_')}__{a.arm}__{a.task}__r{a.rep}"
    root = pathlib.Path(a.out) / run_id
    if (root / "result.json").exists():
        print("exists", run_id); return 0
    work = root / "work"; work.mkdir(parents=True, exist_ok=True)
    env = base.agent_env(a.arm, work)
    env = {k: v for k, v in env.items() if not (k.upper().startswith(('OPENROUTER', 'ANTHROPIC')) or 'API_KEY' in k.upper())}
    system = base.BASE_SYSTEM + "\n\n" + base.ARM_SYSTEM[a.arm]
    user = ts.TASKS[a.task]["prompt"] + "\n\n" + ts.COMMON_RULES
    client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"], max_retries=4)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    log = {"run_id": run_id, "task": a.task, "arm": a.arm, "model": a.model, "provider_requested": a.provider,
           "rep": a.rep, "taskset": a.taskset, "system": system, "user": user, "turns": [], "started": time.time()}
    total, stop, final_text, providers = 0.0, None, "", set()
    last_request, rate_waits = 0.0, []
    pool, hung = ThreadPoolExecutor(max_workers=1), False
    t_start = time.time()
    for turn in range(a.max_turns):
        if total >= a.max_cost: stop = "cost_cap"; break
        if time.time() - t_start > base.RUN_WALL_S: stop = "wall_clock"; break
        resp, err = None, None
        for attempt in range(RATE_RETRIES):
            gap = time.time() - last_request
            if gap < MIN_GAP_S:
                time.sleep(MIN_GAP_S - gap)
            last_request = time.time()
            try:
                fut = pool.submit(lambda: client.chat.completions.create(
                    model=a.model, messages=messages, tools=[BASH_TOOL], max_tokens=16000,
                    extra_body={"usage": {"include": True}, "provider": {"order": [a.provider], "allow_fallbacks": False}}))
                resp = fut.result(timeout=REQUEST_HARD_S)
                if resp.choices and resp.choices[0].finish_reason == "error" and attempt < 2:
                    # Amendment 2: a provider-side generation error is retried (twice), not taken as the agent's reply
                    u0 = resp.usage.model_dump() if resp.usage else {}; total += float(u0.get("cost") or 0.0)
                    log.setdefault("provider_errors", []).append({"turn": turn, "attempt": attempt}); resp = None
                    time.sleep(15); continue
                if resp.choices and resp.choices[0].finish_reason == "error":
                    err, resp = RuntimeError("provider finish_reason error after retries"), None; err.status_code = "finish"
                break
            except FutureTimeout:
                err, hung = RuntimeError(f"request exceeded {REQUEST_HARD_S} s"), True; break
            except RateLimitError as exc:
                err = exc; rate_waits.append(time.time()); time.sleep(min(15 * (attempt + 1), 60))
            except (APIError, APIConnectionError) as exc:
                err = exc; break
        if resp is None:
            stop = "api_error_hang" if hung else f"api_error_{getattr(err, 'status_code', 'conn')}"; log["error"] = str(err)[:2000]; break
        if not resp.choices:
            stop = "empty_response"; log["error"] = str(resp)[:2000]; break
        ch = resp.choices[0]; msg = ch.message
        u = resp.usage.model_dump() if resp.usage else {}
        c = float(u.get("cost") or 0.0); total += c; providers.add(getattr(resp, "provider", None))
        calls = msg.tool_calls or []
        entry = {"turn": turn, "stop_reason": ch.finish_reason, "cost": c, "usage": u, "text": [msg.content] if msg.content else [],
                 "provider": getattr(resp, "provider", None), "tool_calls": []}
        messages.append({k: v for k, v in msg.model_dump().items() if v is not None and k in
                         ("role", "content", "tool_calls", "reasoning", "reasoning_details")})
        if not calls:
            if ch.finish_reason == "length":
                messages.append({"role": "user", "content": "Your reply was cut off. Continue."})
                log["turns"].append(entry); continue
            final_text = msg.content or ""; stop = "end_turn"; log["turns"].append(entry); break
        for tc in calls:
            try:
                args = json.loads(tc.function.arguments or "{}"); cmd = str(args.get("command", ""))
            except json.JSONDecodeError:
                cmd = None
            if tc.function.name != "bash" or cmd is None:
                out, meta = "Error: invalid tool call; use the bash tool with a 'command' string.", {"exit": None, "invalid": True}
            else:
                out, meta = base.run_bash(cmd, work, env)
            entry["tool_calls"].append({"command": cmd if cmd is not None else tc.function.arguments, **meta,
                                        "output_head": out[:3000]})
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": out})
        log["turns"].append(entry)
        print(f"[{run_id}] turn {turn} ${total:.4f} {[t['command'][:70] for t in entry['tool_calls'] if t['command']]}", flush=True)
    else:
        stop = "max_turns"

    m = re.findall(r"FINAL ANSWER:\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*([^\n]*)", final_text)
    raw = re.findall(r"FINAL ANSWER:\s*([^\n]*)", final_text)
    log.update(stop=stop, final_text=final_text, answer=float(m[-1][0]) if m else None,
               answer_unit=m[-1][1].strip() if m else None, answer_raw=raw[-1].strip() if raw else None,
               cost=total, turns_used=len(log["turns"]), seconds=round(time.time() - t_start, 1),
               providers_seen=sorted(p for p in providers if p), rate_limit_waits=len(rate_waits))
    (root / "transcript.json").write_text(json.dumps(messages, indent=1, default=str), encoding="utf-8")
    (root / "result.json").write_text(json.dumps(log, indent=1, default=str), encoding="utf-8")
    print(f"[{run_id}] done stop={stop} answer={log['answer']} {log['answer_unit']} cost=${total:.4f} "
          f"turns={log['turns_used']} {log['seconds']} s providers={log['providers_seen']}", flush=True)
    if hung:
        os._exit(0)  # the hung request thread would otherwise block interpreter exit
    return 0


if __name__ == "__main__":
    sys.exit(main())

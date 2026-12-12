"""Exp 8 harness: the same agent task with an open-weight model through OpenRouter (OpenAI-compatible API).

Everything that is not the API layer is imported from agent_run.py so the two harnesses cannot drift:
system prompts, arms, environment stripping (no API keys reach the agent), the bash runner, limits and output
format. The bash tool is a function tool with the same behaviour as Anthropic's bash tool in Exp 5-7.

Usage: agent_run_oa.py --task T --arm raw|g4spec --model qwen/qwen3.6-27b --provider DeepInfra --rep N --out DIR
       [--taskset tasks] [--max-cost USD] [--max-turns N]
"""
import argparse, importlib, json, os, pathlib, re, sys, time

from openai import OpenAI, APIError, APIConnectionError, RateLimitError

MIN_GAP_S = 6.5        # at most one request per 6.5 s per worker (new-account limit: 20 requests/min/model)
RATE_RETRIES = 40      # 429 responses are retried with backoff and do not count as agent turns

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import agent_run as base  # noqa: E402  (prompts, arms, env, bash runner, limits)

BASH_TOOL = {"type": "function", "function": {
    "name": "bash",
    "description": ("Run a bash command (Git Bash on Windows) and return its combined stdout and stderr. Each call starts a "
                    "fresh shell in your working directory; files persist between calls, cd and variables do not."),
    "parameters": {"type": "object", "properties": {"command": {"type": "string", "description": "The command to run."}},
                   "required": ["command"], "additionalProperties": False}}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True); ap.add_argument("--arm", required=True, choices=["raw", "g4spec"])
    ap.add_argument("--model", required=True); ap.add_argument("--provider", required=True)
    ap.add_argument("--rep", type=int, required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--taskset", default="tasks", choices=["tasks", "tasks_h", "tasks_x"])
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
                resp = client.chat.completions.create(
                    model=a.model, messages=messages, tools=[BASH_TOOL], max_tokens=16000,
                    extra_body={"usage": {"include": True}, "provider": {"order": [a.provider], "allow_fallbacks": False}})
                break
            except RateLimitError as exc:
                err = exc; rate_waits.append(time.time()); time.sleep(min(15 * (attempt + 1), 60))
            except (APIError, APIConnectionError) as exc:
                err = exc; break
        if resp is None:
            stop = f"api_error_{getattr(err, 'status_code', 'conn')}"; log["error"] = str(err)[:2000]; break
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
    return 0


if __name__ == "__main__":
    sys.exit(main())

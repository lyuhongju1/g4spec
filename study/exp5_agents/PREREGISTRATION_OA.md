# Exp 8 pre-registration: an open-weight model (Qwen3.6-27B) with and without g4spec

Motivation: Exp 5-7 found that Claude models (Opus, Sonnet, Haiku 5.5) solve the tasks correctly with or without g4spec.
Only the smallest model gained efficiency. Bamber & Wong (arXiv 2611.21338) report 42% success for Qwen3.6-27B (Q4,
local, with MCP tools) on a silicon-detector Geant4 task. Hypothesis, stated before any Exp 8 run: for a weaker,
open-weight model, g4spec improves correctness, not only efficiency.

Frozen before any Exp 8 main run. The only Exp 8 agent run before freezing is one plumbing check in `pilot_oa/` (g4spec arm,
pb_no_interaction), excluded. Only whether the loop worked was inspected. Hashes are in `PREREGISTRATION_OA.sha256`.

## Design

- Model: `qwen/qwen3.6-27b` through OpenRouter, provider pinned to DeepInfra with no fallback (`agent_run_oa.py`).
  The provider default sampling settings are used and the serving precision is recorded.
  - Difference from Bamber & Wong: they used a Q4 quantised local copy, and our provider serves a higher-precision copy.
- The harness imports the Claude harness's prompts, arms, environment stripping, bash runner and limits (identical
  behaviour). The bash tool is a function tool with the same description and semantics. Every key-like environment
  variable is removed from the agent's commands.
- Two parts:
  - Part A: Exp 5 tasks and rules (`tasks.py`), 6 tasks x 2 arms x 5 reps = 60 runs. Graded with `grade.py` against
    `refs/references.json`.
  - Part B: Exp 6 tasks and rules (`tasks_h.py`, with the buildability rule), 7 tasks x 2 arms x 4 reps = 56 runs.
    Graded with `grade_h.py` against `refs_h/references.json`.
- Order: one random order over all 116 runs (seed 20261212). Two threads share one queue (`run_all_oa.py`).
- Limits per run: 50 turns, 60 min, 20 min per command, cost cap $2.

## Outcomes and analysis (as in Exp 5 and 6)

- Primary: the correct rate per arm, Part A and Part B separately and pooled. Fisher exact test and Wilson intervals.
- Secondary: confidently wrong, silent_build (Part B), false_alarm (Part B), no_answer, cost, turns, failed commands,
  wall time (Mann-Whitney).
- Descriptive: per task, and how every incorrect run failed (from transcripts). Comparison with Bamber & Wong is
  qualitative (different task, quantisation and tools).
- Infrastructure failures are counted as registered and also reported excluded, as before.
- No task, tolerance, reference or outcome will change after the main runs start.

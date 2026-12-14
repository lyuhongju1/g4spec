# Exp 10 pre-registration: raw arm with a geant4_pybind usage guide

## Question

In Exp 9 the g4spec arm received a usage guide for g4spec, while the raw arm received no guide for geant4_pybind. A
reviewer can fairly ask how much of the open-weight gap (raw 42/192, g4spec 182/192 on families 1 to 5) comes from that
documentation difference rather than from g4spec itself. Exp 10 adds one arm, `raw_guide`. It is the raw arm of Exp 9
with a geant4_pybind usage guide of similar length added to the system prompt.

## Design

- Arm `raw_guide`: the same environment as the raw arm of Exp 9 (`.venv-raw`, geant4_pybind 0.1.3, Geant4 11.4.1, no
  g4spec), the same base system prompt and raw-arm text, plus `guide_pybind.md` (568 words, compared with the 625-word
  g4spec arm text). The guide gives a generic, tested template (an electron shower in a lead block, scored by depth and
  per event) and pitfalls of this build. It contains no task-specific content. The template was run once before freezing
  and works as printed.
- Harness: `agent_run_oa_g.py`, which is `exp5_agents/agent_run_oa_e.py` with only the added arm (diff shown in the
  header). Runner: `run_all_oa_g.py` (the Exp 9 queue and spend stop, plus idle priority and a free-memory guard).
- Models and serving: qwen/qwen3.6-27b and openai/gpt-oss-120b through OpenRouter, provider DeepInfra pinned, as in Exp 9.
- Tasks: the 35 tasks of `exp5_agents/tasks_e.py` with their keys and tolerances, unchanged. 3 replicates per model and
  task gives 210 runs. Order is replicate by replicate (seed 20261215), with 3 workers (the laptop is shared).
- Limits as in Exp 9: 50 turns, 60 min per run, 20 min per command, $2 cost cap per run. A total spend stop of $50 is
  set. If it is reached before 210 runs, whole replicates stay incomplete and this is reported.
- Grading: `exp5_agents/grade_e.py`, unchanged.
- Infrastructure failures (machine or network, not the agent) are repeated once, as in Exp 9, and reported.

## Analysis (families 1 to 5, as in Exp 9)

Primary: the correct count of `raw_guide` against the recorded Exp 9 raw arm and the recorded Exp 9 g4spec arm (both
pooled over the two models), each with Fisher's exact test and the task-level check of Exp 9 (per-task correct rates,
Wilcoxon signed-rank test, task-cluster bootstrap with B = 20000, seed 20261213).

Secondary: per model counts, turns, wall time, cost, the share of runs that use all 50 turns, and family 6.

Interpretation, fixed in advance:
- If `raw_guide` is close to the Exp 9 raw arm, documentation explains little of the gap.
- If it is close to the g4spec arm, most of the gap is documentation, and the paper says so.
- Anything in between is reported as the share of the gap that the guide closes:
  (raw_guide - raw) / (g4spec - raw).
The result is reported whatever it shows.

## Caveat registered in advance

The comparison arms were run on 2026-12-11 and 12. Exp 10 runs later, so provider-side changes to the served models
cannot be excluded. The paper states this.

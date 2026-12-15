# Exp 12 pre-registration: raw arm with a corrected geant4_pybind guide

## Question

In Exp 10 the raw arm with a geant4_pybind guide (`raw_guide`) reached 149/192 correct on families 1 to 5, against
182/192 for g4spec. On families 3 to 5 the two arms were level (112 and 113 of 114); 32 of the 33-run lead fell on the
two range families. A rerun of one range miss showed that the guide's template credits each step's deposit to the step
midpoint, which turns a fine depth profile into a comb of spikes. Exp 12 asks whether documentation alone closes the
gap once the template scores depth correctly.

## Design

- Arm `raw_guide2`: identical to `raw_guide` of Exp 10 (same environment `.venv-raw`, geant4_pybind 0.1.3, Geant4
  11.4.1, no g4spec, same base system prompt and raw-arm text), except that the guide is `guide_pybind_v2.md`. It differs
  from `exp10_guide/guide_pybind.md` only in the template's depth scoring, which shares each step's deposit among the
  bins it crosses by path length, and in one added pitfall line that says why. It has 675 words (Exp 10 guide 568,
  g4spec arm text 625) and names no task.
- Tests before freezing, not repeated afterwards: the template runs as printed. The same scoring, applied by the author
  to one proton task (f1_ag_200mev, 0.05 mm bins) and one alpha task (f2_kapton_15mev, 0.5 um bins), gives 4.133 cm
  against a key of 4.109 cm and 170 um against 172.9 um; midpoint scoring gives spikes at 0.42 cm and 74 um
  (`test/range_test.py`).
- Harness `agent_run_oa_t.py` and runner `run_all_oa_t.py` are the Exp 10 files with only the guide file, the arm name
  and the harness file name changed. Models, provider (DeepInfra pinned), 35 tasks of `exp5_agents/tasks_e.py` with
  their keys and tolerances, 3 replicates (210 runs), order seed 20261215, 3 workers, limits (50 turns, 60 min per run,
  20 min per command, $2 per run) and grading (`exp5_agents/grade_e.py`) are unchanged. Total spend stop $25.
- Infrastructure failures are repeated once and reported, as before.

## Analysis (families 1 to 5)

Primary: correct count of `raw_guide2` against the recorded g4spec arm of Exp 9 and the recorded `raw_guide` arm of
Exp 10, pooled over both models, with Fisher's exact test and the task-level check (per-task correct rates, Wilcoxon
signed-rank test, task-cluster bootstrap with B = 20000, seed 20261213).

Secondary: the two range families alone, per-model counts, turns, wall time, cost, family 6.

Interpretation, fixed in advance:
- If `raw_guide2` is close to g4spec, documentation with a sound template closes the gap, and the paper says that the
  interface of g4spec adds little beyond documentation on these tasks.
- If it stays close to `raw_guide`, the template was not the cause, and the paper says so.
- Otherwise the share of the remaining gap closed, (raw_guide2 - raw_guide) / (g4spec - raw_guide), is reported.
The result is reported whatever it shows.

## Caveat registered in advance

The comparison arms ran on 2026-12-11 to 13. Exp 12 runs later, so provider-side changes to the served models cannot
be excluded.

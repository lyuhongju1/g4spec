# Exp 11 pre-registration: g4spec with its pre-run checks switched off

## Question

With a geant4-pybind guide, the raw arm reached 149/192 on families 1 to 5 (Exp 10). The g4spec arm of Exp 9 reached
182/192. Exp 11 asks how much of the remaining g4spec lead comes from its pre-run checks rather than from its
interface, the compact specification with its guide. It adds one arm, `g4spec_nocheck`. This is the g4spec arm of
Exp 9 with every check that is not needed to read the spec switched off.

## Design

- Arm `g4spec_nocheck`: the g4spec environment, system prompt and guide of Exp 9, unchanged. `nocheck_site/sitecustomize.py`
  is put on PYTHONPATH for this arm only, and the installed g4spec is not modified. Its effects:
  - A spec that parses (file, schema with its type and range rules, units) returns no issues. `g4spec validate` then
    reports ok, and no run is blocked by a check. Containment, overlap, dimension, material, source, physics, scoring,
    beam-axis and run-cost checks are all silenced.
  - Geant4's native overlap check in the run worker is switched off.
  - Parse errors are kept, because without a parsed spec no geometry can be built. The run-level refusal of a spec
    with no sensitive volume also stays, because such a run records nothing.
  - Output, summaries, examples and the guide are otherwise unchanged. The guide still tells agents to validate.
  - The layer was tested before freezing. On a spec where the backing overlaps the sensor, normal validation reports
    VOLUME_OVERLAP and refuses the run, while the arm reports ok and runs it. On a valid spec both give the same result.
- Harness: `agent_run_oa_n.py`, which is `exp5_agents/agent_run_oa_e.py` with only the added arm (see its header).
  Runner: `run_all_oa_n.py`, the Exp 10 runner with this arm and order seed 20261216.
- Models, serving, tasks, keys, tolerances, limits and grading: as in Exp 9 and Exp 10. That means
  qwen/qwen3.6-27b and openai/gpt-oss-120b on DeepInfra through OpenRouter; the 35 tasks of `exp5_agents/tasks_e.py`;
  3 replicates (210 runs); 50 turns, 60 min per run, 20 min per command, $2 per run; and `exp5_agents/grade_e.py`.
- 3 workers at idle priority, with no new run while free memory is under 3 GB. Total spend stop: $40. If it is reached
  before 210 runs, whole replicates stay incomplete and this is reported.
- Infrastructure failures (machine or network, not the agent) are repeated once and reported.

## Analysis (families 1 to 5, as before), in `analyze_n.py`, frozen with this file

Primary: `g4spec_nocheck` against the recorded Exp 9 g4spec arm, both models pooled. The test uses Fisher's exact
test and the task-level check of Exp 9 (per-task correct rates, Wilcoxon signed-rank test, task-cluster bootstrap with
B = 20000, seed 20261213).

Secondary:
- `g4spec_nocheck` against the Exp 10 raw_guide arm, with the same tests.
- The share of the g4spec lead over raw_guide that is lost without checks:
  (g4spec - nocheck) / (g4spec - raw_guide).
- Per model counts, turns, cost and family 6.
- Re-validation (`revalidate_n.py`). Every spec an agent in this arm actually ran (`work/g4spec_runs/*/spec.input.txt`)
  is validated again with the normal checks. This gives the number of runs that executed at least one spec with errors,
  their error codes, and the correct rate of those runs against the others. A sanity test on the 445 specs executed in
  the Exp 9 g4spec arm found no errors, as expected.

Interpretation, fixed in advance:
- If `g4spec_nocheck` is close to g4spec, the checks add little to correctness on these tasks, and the remaining lead
  over the guide arm belongs to the interface.
- If it falls toward raw_guide, the checks carry that lead.
- Either way, the re-validation shows how often agents on these tasks wrote specs that the checks would have stopped.
The result is reported whatever it shows.

## Caveats registered in advance

The tasks use simple geometries, where specification errors may be rare. Without such errors, switching off the checks
cannot change an outcome. This arm runs after the arms it is compared with, so changes in the served models cannot be
excluded.

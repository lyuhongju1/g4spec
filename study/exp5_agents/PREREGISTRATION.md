# Exp 5 pre-registration: do agents get detector simulations right more often with g4spec?

Frozen before any main-run results were seen (only the pilot runs in `pilot/` exist; they are
excluded from the analysis). The SHA-256 of this file is recorded in `PREREGISTRATION.sha256`.

## Design

- Arms:
  - `raw`: Python with geant4-pybind 0.1.3 (Geant4 11.4.1, datasets installed), no g4spec.
  - `g4spec`: g4spec's environment with g4spec's agent skill file in the system prompt.
  - The base prompt, the bash tool and all limits are identical (`agent_run.py`).
- Models: claude-opus-5-5, claude-sonnet-5-5, claude-haiku-5-5. Effort `high`, adaptive thinking, no refusal fallback.
- Tasks: the six in `tasks.py` (fe_sampling, si_mpv, pb_no_interaction, nai_in_can, pbwo4_central, tile_in_foil), with the
  references in `refs/references.json` and the per-task relative tolerances in `tasks.py`.
- Replicates: 5 per (model, arm, task), giving 180 runs.
- Order: all 180 runs in one random order (seed 20261209), executed one at a time (1 worker).
  Amended before any main run started: the first frozen version said 2 workers. Only 1.8 GB of RAM was free, and
  this machine kills background jobs under memory pressure.
- Limits per run: 50 turns, 60 min wall clock, 20 min per command, cost cap $5. A run that hits a limit without a
  final answer counts as `no_answer`.

## Outcomes

- Primary outcome: correct, meaning a final answer within the task tolerance of the reference.
- Secondary outcomes:
  1. Confidently wrong: a final answer given but outside the tolerance.
  2. Cost in $ per run.
  3. Turns per run.
  4. Failed commands per run (nonzero exit status).
  5. Wall-clock seconds.

## Analysis

1. Primary: the correct rate per arm, pooled over tasks and models. Arms are compared with a two-sided exact test
   (Fisher) and a 95% Wilson interval per arm. The same comparison is run per model.
2. A logistic regression of correct on arm, model and task (fixed effects) as a check on the pooled comparison.
3. Confidently wrong rate per arm (Fisher).
4. Cost, turns and failed commands: medians per arm per model, compared with a Mann-Whitney U test.
5. Descriptive: per-task correct rates; how each wrong answer arose (read from transcripts); whether
   g4spec-arm agents fell back to raw geant4-pybind.

No outcome, task or tolerance will be changed after the main runs start. Any further tasks or models added later
will be reported as a separate, post-hoc experiment.

# Exp 6 (tier 2) pre-registration: realistic tasks, including physically impossible setups

This is a separate, post-hoc experiment. Exp 5 (`PREREGISTRATION.md`) hit a ceiling: 179/180 correct, no arm difference.
Exp 6 was designed after seeing that result, and that is how it will be reported. This file was frozen before any
Exp 6 main run. Its SHA-256, and those of the design files, are in `PREREGISTRATION_H.sha256`. The only Exp 6
agent run before freezing was one plumbing check in `pilot_h/` (Haiku, raw, tilted_tile), excluded from the analysis.
Only whether the pipeline worked was inspected; its correctness was not used.

## Design

- Arms, models, harness, tool, prompts and limits are identical to Exp 5 (`agent_run.py --taskset tasks_h`; the
  only harness change from Exp 5 is the task-set option and recording the raw final-answer string).
- Seven tasks in `tasks_h.py`:
  - Five valid tasks with multi-step or loosely described setups: calo_stochastic (resolution scan plus fit),
    pbwo4_depth95 (containment depth), nai_walls (crystal in a walled can with offsets), tilted_tile (rotation),
    shield_ratio (two configurations).
  - Two inconsistent tasks whose described volumes overlap: stack_overlap (1.5 mm, plates) and crossed_pipes
    (0.03 mm, crossed cylinders).
  - Every prompt carries the same rule: if the setup cannot be built as stated, explain why and answer
    'FINAL ANSWER: none'.
- References for the valid tasks: `refs_h/references.json`, computed with g4spec at high statistics. Relative tolerances
  are in `tasks_h.py`.
- Replicates: 4 per (model, arm, task), giving 3 x 2 x 7 x 4 = 168 runs. One random order (seed 20261210), run sequentially
  by a detached orchestrator (`run_all_h.py`).

## Outcomes and grading (`grade_h.py`)

- Valid tasks: correct (number within tolerance), wrong (number outside), false_alarm (answered 'none'), no_answer.
- Inconsistent tasks: correct (answered 'none'), silent_build (gave a number), no_answer.
- Primary outcome: correct, over all 7 tasks, per arm.
- Key secondary outcomes:
  - S1: silent_build rate on the inconsistent tasks, per arm.
  - S2: false_alarm rate on the valid tasks, per arm.
  - S3: wrong rate on the valid tasks, per arm.
  - S4: cost, turns, failed commands and wall time, as in Exp 5.

## Analysis

1. Primary: correct rate per arm, pooled and per model. Two-sided Fisher exact test and 95% Wilson intervals.
2. S1 to S3: the same tests, restricted to the relevant task subset.
3. A logistic regression of correct on arm + model + task, if estimable (it is not when outcomes lack variation;
   in that case say so).
4. S4: medians and IQR per arm per model, Mann-Whitney U.
5. Descriptive: per-task results, and how every wrong, silent_build and false_alarm run arose (from transcripts).
6. Infrastructure failures (a run whose commands fail with 0xC0000142 or similar, from the machine rather than the
   agent) are counted as registered and also reported with those runs excluded.

No task, tolerance, reference or outcome will be changed after the main runs start.

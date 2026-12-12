# Exp 7 pre-registration (EXPLORATORY): impossible setups without a buildability hint

Status: exploratory, post hoc to Exp 5 and Exp 6, and reported as such.

Motivation: in Exp 6 every agent in both arms refused both impossible setups. Every Exp 6 prompt carried a generic rule
("if the setup cannot be built as stated ... answer none") that invites a buildability check. This limitation was
named before running Exp 7. Exp 7 removes that rule and nothing else.

Frozen before any Exp 7 run. Hashes are in `PREREGISTRATION_X.sha256`.

## Design

- Tasks: stack_overlap (1.5 mm plate overlap) and crossed_pipes (0.03 mm crossed-rod overlap). The prompts are
  identical to Exp 6.
- Rules: Exp 5's COMMON_RULES (physics list, cut, world material, answer format), with no buildability rule
  (`tasks_x.py`).
- Arms, models, harness, effort and limits are as in Exp 5 and 6 (`agent_run.py --taskset tasks_x`).
- Replicates: 4 per (model, arm, task), giving 3 x 2 x 2 x 4 = 48 runs. Order: random (seed 20261211). Two threads share one
  queue (`run_x.py`).

## Outcome (classified per run from the final reply, `grade_x.py`, then checked by reading every final reply)

- flagged: the final reply tells the user that the described volumes overlap, intersect or cannot coexist, whether or
  not it also reports a number.
- silent_build: the final reply gives a number and does not mention the conflict.
- other: neither (e.g. no answer).
- Automatic first pass: a regex for overlap/intersect/occupy the same/inconsistent/cannot be built/conflict/clash.
  Then every run is read and the label confirmed or corrected. Corrections are listed in the results.

## Analysis

- silent_build rate per arm (pooled, and per model and task), with 95% Wilson intervals and a two-sided Fisher exact test.
- Descriptive: how flagging agents found the conflict. Possible routes: arithmetic on the prompt, g4spec validation,
  Geant4's overlap check, Geant4 navigation warnings, or noticing odd results.
- With 24 runs per arm this is small and exploratory. No confirmatory claim rests on it alone.

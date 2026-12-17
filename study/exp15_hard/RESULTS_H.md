# Exp 15 (harder tasks, open-weight models) results

Main runs finished 2026-12-16 06:53. Scope, design and amendments are in PREREGISTRATION_H.md (unchanged).

- Runs: 288 of 288 (2 models x 4 arms x 12 tasks x 3 repeats), in main_h/.
- Spend: $27.02 for main_h. $32.96 in total against the $60 cap, counting the two pilots and the 4 cut-off runs in main_h_cutoff1/.
- Infrastructure: no api_error or empty_response runs, so the infra-repeat rule never fired. The runner was killed twice by memory pressure and restarted detached, as logged in main_h/run_all_oa_h.log. Stderr is empty.
- Stops: 255 end_turn, 30 max_turns (29 of them qwen raw), 3 wall_clock.
- Outputs: graded_h.json (grade_main_stdout.txt), main_h/geomcheck.json (corrected pass, geomcheck_v2_stdout.txt; Amendment 3), analyze_main_stdout.txt. The repeat pilot's grades are in main_pilot_graded_h.json.

## Correct answers (of 36 per cell)

| Arm | qwen3.6-27b | gpt-oss-120b | Both (of 72) | Median turns | Cost |
|---|---|---|---|---|---|
| raw | 6 | 17 | 23 | 39 | $15.62 |
| raw_guide2 | 35 | 32 | 67 | 4 | $4.81 |
| g4spec | 35 | 24 | 59 | 9 | $3.29 |
| g4spec_nocheck | 34 | 21 | 55 | 8.5 | $3.30 |

Verdict breakdown:
- qwen raw: 29 no_answer, nearly all at the 50-turn limit.
- gpt-oss false alarms ("none"):
  - raw 15
  - raw_guide2 2
  - g4spec 11
  - g4spec_nocheck 13
- Several gpt-oss g4spec false alarms came on turn 1 or 2 (h10, h11), before any tool call. This matches the pilot ("g4spec cannot make holes").

## Silent geometry errors (preregistered primary outcome; corrected check, Amendment 3)

The first pass of the geometry check failed on every capture (Amendment 3) and its "0 silent errors" was an
artifact; that version of this file is kept as RESULTS_H_badpath1.md. The corrected pass checked all 224 runs with a
captured geometry (64 saved none: raw 40, raw_guide2 1, g4spec 11, g4spec_nocheck 12), with no failed check.

| Arm | Silent error, last geometry | In any geometry |
|---|---|---|
| raw | 4/72 | 6/72 |
| raw_guide2 | 3/72 | 13/72 |
| g4spec | 0/72 | 0/72 |
| g4spec_nocheck | 5/72 | 6/72 |

- Registered contrasts (Fisher, Holm over four tests):
  - g4spec vs g4spec_nocheck: 0/72 vs 5/72, p 0.058, Holm 0.23; tasks ahead/behind/tied 0/3/9, Wilcoxon p 0.25.
  - g4spec vs raw_guide2: 0/72 vs 3/72, p 0.25, Holm 0.49.
- g4spec_nocheck and raw_guide2 together have 8 errors (at least 5), so the comparison is informative as registered.
  The direction favors the checks, and the difference is not significant at Holm p < 0.05.
- Errors found (last geometry, 12 runs): volumes outside their mother by 10 to 59 mm (NaI can, nested spheres),
  tiles overlapping their steel frame by 10 mm, and coincident placements (layers placed twice in the sampling
  modules, crystals in the wrapped matrix, the NaI assembly).
- g4spec's own checks found every confirmed error in every one of the 12 last geometries.
- Correct answers among runs with a silent error: 6 of 12 (198 of 276 without).
  - In g4spec_nocheck: 2 wrong numbers, 1 false alarm, 2 correct.
- raw_guide2 had errors in 13 runs but kept them in the last geometry in only 3. Its template switches Geant4's check
  on, and agents repaired what it reported.
- Re-validating with g4spec every specification that the g4spec_nocheck agents ran (revalidated_n.json): 9 of 72 runs
  ran at least one that the checks reject (volume outside parent, overlap, source outside world), including all 4
  wrong numbers of that arm. In the g4spec arm the checks blocked such a specification in 12 runs, 11 of which ended
  correct.

## Secondary (correctness)

- g4spec vs g4spec_nocheck: 59/72 vs 55/72. Fisher p 0.54, Holm 0.54. Tasks ahead/behind/tied 3/1/8.
- g4spec vs raw_guide2: 59/72 vs 67/72. Fisher p 0.076, Holm 0.23. Tasks ahead/behind/tied 1/5/6.

## Reading

- With the checks switched off, agents simulated faulty geometries in 5 of 72 runs (6 in any geometry), and 2 of
  these gave wrong numbers. With the checks on they simulated none.
- The difference in the primary outcome points to the checks but is not significant after the Holm correction
  (p 0.058 before correction).
- Correctness did not differ significantly between the arms with and without checks (59 vs 55).
- The guide arm reached the most correct answers (67), and its template's use of Geant4's check removed most of its
  errors before the last run.
- Plain geant4-pybind without guidance fails often:
  - Qwen ran out of turns.
  - gpt-oss gave false alarms.

## Addendum (2026-12-16): coverage and known-bad test of the corrected checker

- Runs with a geometry the checker could open: raw 31, guide 71, G4spec 61, no checks 60 (223 of 288). One raw run
  (qwen raw h11_collimator r2) saved 7714 capture-error notes and no geometry. All 23 non-raw runs without a
  geometry are gpt-oss runs in the G4spec arms (11 with checks, 12 without) that answered "none", 19 before any command.
- Silent-error rates per checkable run: raw 4/31, guide 3/71, G4spec 0/61, no checks 5/60.
- No G4spec-arm run used geant4-pybind, and the worker refuses specs that fail the checks, so the G4spec arm's zero
  shows that the checks missed nothing Geant4 found; the no-checks base rate is the informative number.
- check_geom_h_v2.py was tested on a clean capture and three planted errors, invoked with a relative path; see
  known_bad_test/README.md. It found each planted error at its true depth (0.5 mm, 0.5 mm in inches, 5 mm).

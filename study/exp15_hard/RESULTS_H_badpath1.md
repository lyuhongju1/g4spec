# Exp 15 (harder tasks, open-weight models) results

Main runs finished 2026-12-16 06:53. Scope, design and amendments are in PREREGISTRATION_H.md (unchanged).

- Runs: 288 of 288 (2 models x 4 arms x 12 tasks x 3 repeats), in main_h/.
- Spend: $27.02 for main_h. $32.96 in total against the $60 cap, counting the two pilots and the 4 cut-off runs in main_h_cutoff1/.
- Infrastructure: no api_error or empty_response runs, so the infra-repeat rule never fired. The runner was killed twice by memory pressure and restarted detached, as logged in main_h/run_all_oa_h.log. Stderr is empty.
- Stops: 255 end_turn, 30 max_turns (29 of them qwen raw), 3 wall_clock.
- Outputs: graded_h.json (grade_main_stdout.txt), main_h/geomcheck.json (geomcheck_main_stdout.txt), analyze_main_stdout.txt. The repeat pilot's grades are in main_pilot_graded_h.json.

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

## Silent geometry errors (preregistered primary outcome)

The CheckOverlaps referee and the g4spec checks found 0 silent errors in the last captured geometry, in all 288 runs. "Any geometry" was also 0.
- 64 runs have no captured geometry, mostly runs that never reached beamOn:
  - raw 40
  - raw_guide2 1
  - g4spec 11
  - g4spec_nocheck 12
- The referee is known to detect such errors, because it flagged the coincident-placement error in the first pilot (gpt raw h5).
- Preregistered contrasts on silent errors: g4spec vs g4spec_nocheck 0/72 vs 0/72, and g4spec vs raw_guide2 0/72 vs 0/72. Both give p = 1.

## Secondary (correctness)

- g4spec vs g4spec_nocheck: 59/72 vs 55/72. Fisher p 0.54, Holm 1. Tasks ahead/behind/tied 3/1/8.
- g4spec vs raw_guide2: 59/72 vs 67/72. Fisher p 0.076, Holm 0.30. Tasks ahead/behind/tied 1/5/6.

## Reading

- On these harder tasks neither model produced a geometry with a silent overlap that the referee could see, so the primary outcome cannot separate the arms.
- The arms differ instead in whether an answer is reached at all:
  - Plain Geant4 without guidance fails often (qwen by running out of turns, gpt-oss by false alarms).
  - Either the guide or g4spec fixes this for qwen.
  - For gpt-oss, g4spec trails the guide arm because of false alarms about g4spec's abilities.

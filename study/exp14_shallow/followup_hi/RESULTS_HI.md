# Exp 14 follow-up results (exploratory, 2026-12-17)

Plan: PLAN.md (written before the runs). Runner run_hi.py, analysis analyze_hi.py, output analyze_hi_out.txt.
G4spec 0.1.1 from g4spec-release, 50 000 events per arm, seeds 500-504.

| arm | shift of mean edep_total vs correct | z |
|---|---|---|
| null (correct, second seed) | -0.041% +- 0.050% | -0.81 |
| 1 um | -0.073% +- 0.050% | -1.45 |
| 10 um | -0.968% +- 0.050% | -19.42 |
| 100 um | -4.800% +- 0.049% | -98.63 |

Correct arm: 170.291 +- 0.061 MeV.

Reading: the 10 um overlap (50 scintillator layers each moved 10 um into the lead) shifts the result by about 1%,
which the registered runs (2000 events, precision about 0.25%) could not resolve. 1 um shows no measurable shift.
The shift is not linear in depth (about 1% at 10 um, 4.8% at 100 um, 17.9% at 1 mm in Table 3 of the paper). The
registered result of Exp 14 is unchanged; this follow-up is reported separately as exploratory.

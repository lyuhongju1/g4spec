# Exp 14 results: shallow overlaps (PREREGISTRATION_S.md, frozen 2026-12-15 12:56)

30 of 30 runs completed (6 cases x correct, null and 3 depths), one worker at below-normal priority, CPU only.
Analysis: analyze_s.py -> analyze_s_out.txt, analysis_s.json.

Primary (mean total sensitive energy, mistake vs correct; measurable at |z| >= 3.2):

| Case | 1 um | 10 um | 100 um | precision (1 SE) |
|---|---|---|---|---|
| A1 sampling calorimeter (50 flat overlaps) | -0.09% (z -0.35) | -0.69% (z -2.80) | **-4.59% (z -18.6)** | 0.25% |
| A2 crystal matrix (40 overlaps) | +0.09% (1.10) | +0.07% (0.81) | -0.02% (-0.18) | 0.08-0.10% |
| A3 NaI protruding from can (curved) | +1.1% (0.22) | +2.2% (0.44) | +0.4% (0.09) | 5% (isotropic source, few hits) |
| A4 silicon telescope (6 thin overlaps) | +9.1% (1.34) | +0.1% (0.03) | -4.3% (-0.99) | 4-7% (Landau tail of the mean) |
| B1 sphere against sphere (curved) | +0.31% (0.88) | -0.01% (-0.03) | +0.11% (0.31) | 0.35% |
| B2 sphere in a hole (curved) | +1.3% (1.21) | +0.7% (0.64) | -0.3% (-0.28) | 1.1% |

Null arms (same geometry, other seed): none measurable (largest |z| 1.30), so the noise estimates hold.
Navigation: no Geant4 exception warning or error, no stuck-track message and no failed run in any of the 30 runs.
Per-volume results in B (secondary): no measurable shift. A3 photopeak fraction 0.0049 in every arm (0.0051 at 10 um).

Reading as registered: no 1 um or 10 um overlap gave a measurable shift or a navigation problem. Overlaps of 10 um or
less did not change these results at the reached precision (0.1 to 0.35% in A1, A2 and B1; 1 to 7% in the low-
statistics cases A3, A4 and B2). At 100 um the sampling calorimeter shifted by -4.6% (50 overlaps, each removing
100 um of a 4 mm scintillator). The geometric expectation there is about -2.5% from the scintillator thickness lost
alone (not a test). The 10 um point of A1 (-0.69%, z -2.8) lies below the threshold but in the same direction.
In the other cases 100 um gave no measurable shift.

Limits: A3, A4 and B2 have coarse precision, so shifts of a few percent there would not have been seen. Part C (the
published LArIAT and MOLLER files) was not run at the time of this summary, which was written first. It was run
afterward; see partC/RESULTS_C.md for its results and for where the edits departed from the registered wording.

## Exploratory follow-up (2026-12-17)

A higher-statistics rerun of A1 (50 000 events per arm, new seeds; followup_hi/) measured -0.97% +- 0.05% at 10 um
(z -19), -0.07% +- 0.05% at 1 um and -4.80% at 100 um. The 10 um shift is real but was below the resolution of the
registered runs. See followup_hi/RESULTS_HI.md.

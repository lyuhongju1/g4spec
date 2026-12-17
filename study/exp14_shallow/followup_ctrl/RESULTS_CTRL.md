# Exp 14 control: results (exploratory, see PLAN.md)

Run 2026-12-17. 50 000 events per arm, seeds 600-606. The run was stopped once by the host for low memory after six
arms and resumed for the last (d100_scintwins); results.jsonl holds all seven. The code changes for 0.1.3 were made in
the repository while the run was going (a validation warning and the guide); neither touches transport.

See analyze_ctrl_out.txt. Shifts against the correct geometry (170.420 +- 0.060 MeV):

| Arm | 10 um | 100 um |
|---|---|---|
| overlap (the mistake) | -0.99 +- 0.05 % | -4.85 +- 0.05 % |
| legal, overlap region given to lead | -0.26 +- 0.05 % | -1.97 +- 0.05 % |
| legal, overlap region given to scintillator | +0.32 +- 0.05 % | +3.93 +- 0.05 % |

The overlap lies below both legal layouts: by 0.74 points (z -14.8) and 1.32 points (z -26.5) at 10 um, and by 2.88
(z -59.6) and 8.79 (z -179) at 100 um. Reading fixed in PLAN.md: it matches neither control, so the overlap itself
changes the result beyond the displaced material. The 10 um overlap repeats followup_hi (-0.97 +- 0.05 %) with new seeds.
The mechanism in Geant4's navigation was not traced.
